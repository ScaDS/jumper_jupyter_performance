"""The cells of a generated ECCO usecase, from a pair and its generator.

The payload is the slow submission **verbatim**, run once per scaled input:

    answers = []
    for scaled_input in scaled_inputs:
        with ProgramIO(scaled_input) as program_io:
            <the submission, indented>
        answers.append(program_io.output)

Indented rather than wrapped in a function, because a submission is
module-level code: ``global`` statements, ``from x import *`` and
``if __name__ == "__main__"`` keep meaning what they meant. Only lines that
start code are moved; a line inside a multi-line string is left where it is,
or the string would change. A submission indented with tabs gets tabs, so the
indentation stays consistent under every tab width.

What cannot be wrapped is left out with a reason rather than repaired: a
submission that binds a name the harness relies on, or one that no longer
compiles once indented. The exception is a pair listed in the build
config's ``renamed``: its clashing names are renamed by hand
(``rename_bound_names``), and nothing else of it changes.
"""

from __future__ import annotations

import ast
import io
import tokenize
from pathlib import Path

from jumper_ablations.ecco.generators import Generator

PROGRAM_IO_PATH = Path(__file__).resolve().parent.parent / "verification" / "program_io.py"
REVIEW_SOURCE = "%perfmonitor_ai_review --benchmark --replay-mode full"
SETUP_SOURCE = "%load_ext jumper_extension\n%perfmonitor_fast_setup"

# Names the harness cells and the payload's own loop rely on. A submission
# that rebinds one breaks the loop around it - the modules ProgramIO resolves
# at call time among them; ``import os`` rebinding ``os`` to itself is fine.
RESERVED_NAMES = frozenset(
    {
        "answers",
        "scaled_inputs",
        "scaled_input",
        "ProgramIO",
        "program_io",
        "_KeptBytes",
        "_read_line",
        "builtins",
        "io",
        "os",
        "sys",
        "tempfile",
        "threading",
        "zlib",
    }
)


class WrapError(ValueError):
    """The submission cannot be run as a payload cell; the message says why."""


def _bound_names(tree: ast.Module) -> set[str]:
    """Names the submission binds at module level, other than by ``import x``.

    Function and class bodies and comprehensions have scopes of their own and
    are not searched, except for ``global`` statements, which bind at module
    level wherever they stand.
    """
    names: set[str] = set()
    scoped = (
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef,
        ast.Lambda,
        ast.ListComp,
        ast.SetComp,
        ast.DictComp,
        ast.GeneratorExp,
    )

    def visit(node: ast.AST, top: bool) -> None:
        if isinstance(node, ast.Global):
            names.update(node.names)
        if top:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                names.add(node.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    bound = (alias.asname or alias.name).split(".")[0]
                    if isinstance(node, ast.ImportFrom) or alias.asname not in (None, alias.name):
                        names.add(bound)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                names.add(node.name)
        inner = top and not isinstance(node, scoped)
        for child in ast.iter_child_nodes(node):
            visit(child, inner)

    visit(tree, True)
    return names


_NESTED_SCOPES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
)


def _occurrences(tree: ast.Module, name: str) -> list[tuple[ast.Name, bool]]:
    """Every ``ast.Name`` of *name*, and whether it is outside function and class bodies."""
    found: list[tuple[ast.Name, bool]] = []

    def visit(node: ast.AST, top: bool) -> None:
        if isinstance(node, ast.Name) and node.id == name:
            found.append((node, top))
        inner = top and not isinstance(node, _NESTED_SCOPES)
        for child in ast.iter_child_nodes(node):
            visit(child, inner)

    visit(tree, True)
    return found


def _other_bindings(tree: ast.Module) -> set[str]:
    """Names bound other than by assignment: arguments, definitions, imports, handlers."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
    return names


def rename_bound_names(program: str, names: dict[str, str]) -> str:
    """*program* with each name of *names* renamed from its first binding on.

    For a submission that clashes with the cell around it: one that binds a
    name of ``RESERVED_NAMES``, or rebinds a builtin that its next input calls
    again in the same namespace. A load before the first binding still reads
    the builtin (``list(map(...))`` above ``list = [...]``) and is left alone.
    Source order decides that only for module-level code, so a name used in a
    function or class body, or bound other than by assignment, is refused, as
    is a new name the program already uses. Comments, layout and every other
    token stay as they were.
    """
    try:
        tree = ast.parse(program)
    except SyntaxError as error:
        raise WrapError(f"does not parse: {error}") from error
    lines = program.split("\n")
    identifiers = {
        token.string
        for token in tokenize.generate_tokens(io.StringIO(program).readline)
        if token.type == tokenize.NAME
    }
    other_bindings = _other_bindings(tree)
    edits: list[tuple[int, int, str, str]] = []
    for old, new in names.items():
        if new in identifiers:
            raise WrapError(f"cannot rename {old} to {new}: the program already uses {new}")
        if old in other_bindings:
            raise WrapError(f"cannot rename {old}: it is bound other than by assignment")
        occurrences = _occurrences(tree, old)
        if any(not top for _, top in occurrences):
            raise WrapError(f"cannot rename {old}: a function or class body uses it")
        bindings = [
            (node.lineno, node.col_offset)
            for node, _ in occurrences
            if isinstance(node.ctx, (ast.Store, ast.Del))
        ]
        if not bindings:
            raise WrapError(f"cannot rename {old}: the program never binds it")
        first = min(bindings)
        for node, _ in occurrences:
            if (node.lineno, node.col_offset) >= first:
                # col_offset counts UTF-8 bytes; the line is indexed by characters.
                line = lines[node.lineno - 1]
                column = len(line.encode("utf-8")[: node.col_offset].decode("utf-8"))
                edits.append((node.lineno - 1, column, old, new))
    for row, column, old, new in sorted(edits, reverse=True):
        line = lines[row]
        assert line[column : column + len(old)] == old, (row, column, old)
        lines[row] = line[:column] + new + line[column + len(old) :]
    renamed = "\n".join(lines)
    try:
        compile(
            renamed,
            "<renamed>",
            "exec",
        )
    except SyntaxError as error:
        raise WrapError(f"does not compile once renamed: {error}") from error
    return renamed


def _rows_inside_strings(program: str) -> set[int]:
    """1-based rows that begin inside a token started on an earlier row."""
    rows: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(program).readline):
            if token.end[0] > token.start[0]:
                rows.update(range(token.start[0] + 1, token.end[0] + 1))
    except (tokenize.TokenError, SyntaxError) as error:
        raise WrapError(f"cannot tokenize: {error}") from error
    return rows


def _indent_unit(program: str) -> str:
    for line in program.splitlines():
        leading = line[: len(line) - len(line.lstrip())]
        if "\t" in leading:
            return "\t"
    return "    "


def indent(program: str, prefix: str) -> str:
    """*program* with every line that starts code moved under *prefix*."""
    inside = _rows_inside_strings(program)
    return "\n".join(
        line if number in inside or not line.strip() else prefix + line
        for number, line in enumerate(program.split("\n"), start=1)
    )


def payload_source(program: str) -> str:
    """The payload cell for *program*, or WrapError saying why there is none."""
    program = program.rstrip("\n")
    try:
        tree = ast.parse(program)
    except SyntaxError as error:
        raise WrapError(f"does not parse: {error}") from error
    clashes = sorted(_bound_names(tree) & RESERVED_NAMES)
    if clashes:
        raise WrapError(f"binds {', '.join(clashes)}, which the harness relies on")

    unit = _indent_unit(program)
    source = (
        "answers = []\n"
        "for scaled_input in scaled_inputs:\n"
        f"{unit}with ProgramIO(scaled_input) as program_io:\n"
        f"{indent(program, unit * 2)}\n"
        f"{unit}answers.append(program_io.output)\n"
    )
    try:
        compile(
            source,
            "<payload>",
            "exec",
        )
    except SyntaxError as error:
        raise WrapError(f"does not compile once indented: {error}") from error
    return source


def harness_source() -> str:
    """Standard input and output for a submission inside the kernel."""
    return (
        "import sys\n"
        "import zlib\n"
        "\n"
        "# IPython's own exit() and quit() end the kernel. A submission that stops\n"
        "# early with them means the interpreter's.\n"
        "exit = quit = sys.exit\n"
        "\n"
        "# AtCoder judged these submissions on Python 3.8, which converts ints of\n"
        "# any length to and from str. Since 3.11 that stops at 4300 digits.\n"
        "if hasattr(sys, \"set_int_max_str_digits\"):\n"
        "    sys.set_int_max_str_digits(0)\n"
        "\n"
        "\n" + PROGRAM_IO_PATH.read_text(encoding="utf-8")
    )


def generator_source(generator: Generator) -> str:
    return generator.source


def inputs_source(step: int, count: int, checksum: int) -> str:
    return (
        f"STEP = {step}\n"
        f"COUNT = {count}\n"
        "scaled_inputs = [generate_input(seed, STEP) for seed in range(COUNT)]\n"
        "# The inputs this usecase was calibrated on and is verified on.\n"
        f'assert zlib.crc32("\\0".join(scaled_inputs).encode()) == {checksum}\n'
    )


def support_source(generator: Generator) -> str:
    """What a measured program runs against during the build: no inputs cell."""
    return harness_source() + "\n\n" + generator_source(generator)
