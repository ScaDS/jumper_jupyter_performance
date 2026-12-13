"""Measuring a generated ECCO usecase on input files instead of in its prefix.

A usecase from cli.build_ecco states its inputs as code: the prefix defines
``generate_input(seed, step)`` and one cell binds
``scaled_inputs = [generate_input(seed, STEP) for seed in range(COUNT)]``.
Running that inside every measurement would put the generator's time and
memory into every number, so the inputs are written to files once and each
measured process reads them: the prefix *without* the cell that binds
``scaled_inputs`` is the support a program runs against.

Every usecase of one problem shares one generator, so the files for a step
are written once for as many seeds as the most demanding of them needs, and a
usecase reads its first ``COUNT``. The checksum it was calibrated with is
what says those files are the inputs it was built on.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import zlib
from pathlib import Path

from jumper_ablations.usecases.notebook import cell_source, read_notebook
from jumper_ablations.usecases.registry import Usecase
from jumper_ablations.verification.measure import plain_python, run_child
from jumper_ablations.verification.schema import STATUS_OK, Measurement

INPUTS_NAME = "scaled_inputs"


class InputsError(RuntimeError):
    """The input files could not be written, or are not the calibrated ones."""


def answer_digest(answer: object) -> str:
    """An expected answer fingerprinted the way child.py fingerprints a produced one.

    A copy, because child.py imports nothing from the harness: token-wise, so
    that whitespace never decides.
    """
    return hashlib.sha1(" ".join(str(answer).split()).encode("utf-8")).hexdigest()


def inputs_checksum(texts: list[str]) -> int:
    """One number for a whole input list, as the notebook asserts it."""
    return zlib.crc32("\0".join(texts).encode("utf-8"))


def binds_inputs(source: str) -> bool:
    """Whether *source* assigns ``scaled_inputs`` anywhere."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    return any(
        isinstance(node, ast.Name)
        and node.id == INPUTS_NAME
        and isinstance(node.ctx, ast.Store)
        for node in ast.walk(tree)
    )


def _prefix_cells(usecase: Usecase) -> list[str]:
    notebook = read_notebook(usecase.notebook_path)
    return [
        plain_python(cell_source(notebook, index))
        for index in usecase.layout.prefix_indices
        if notebook.cells[index].get("cell_type") == "code"
    ]


def full_prefix(usecase: Usecase) -> str:
    """The prefix as the kernel runs it, generating its own inputs."""
    return "\n\n".join(_prefix_cells(usecase))


def support_prefix(usecase: Usecase) -> str:
    """The prefix a measured program runs against: no input generation."""
    return "\n\n".join(
        source for source in _prefix_cells(usecase) if not binds_inputs(source)
    )


def input_paths(directory: Path, count: int) -> list[Path]:
    return [Path(directory) / f"input_{seed:03d}.txt" for seed in range(count)]


def read_inputs(paths: list[Path]) -> list[str]:
    return [path.read_text(encoding="utf-8") for path in paths]


def write_inputs(
    support: str,
    step: int,
    count: int,
    directory: Path,
    timeout_s: float,
) -> list[Path]:
    """``generate_input(seed, step)`` for every seed below *count*, as files.

    Files already there are kept: the directory is named for one generator
    and one step, so a file in it can only hold that input.
    """
    paths = input_paths(directory, count)
    if all(path.is_file() for path in paths):
        return paths
    measurement, result = run_child(
        "inputs",
        {
            "kind": "ecco_inputs",
            "support": support,
            "step": step,
            "count": count,
            "directory": str(directory),
        },
        timeout_s,
    )
    if measurement.status != STATUS_OK:
        raise InputsError(
            f"writing {count} inputs at step {step} into {directory}: "
            f"{measurement.status} {measurement.error or result.get('error', '')}"
        )
    return paths


def check_inputs(paths: list[Path], expected_checksum: int) -> None:
    actual = inputs_checksum(read_inputs(paths))
    if actual != expected_checksum:
        raise InputsError(
            f"inputs {paths[0].parent} have checksum {actual}, the usecase "
            f"was calibrated on {expected_checksum}: the generator changed "
            "since it was built"
        )


def measure_cell(
    label: str,
    support: str,
    program: str,
    inputs: list[Path],
    timeout_s: float,
    memory_limit_bytes: int | None = None,
) -> tuple[Measurement, list[str]]:
    """A cell over *inputs*, and the fingerprint of each of its answers."""
    measurement, result = run_child(
        label,
        {
            "kind": "ecco_cell",
            "support": support,
            "program": program,
            "inputs": [str(path) for path in inputs],
        },
        timeout_s,
        memory_limit_bytes,
    )
    return measurement, list(result.get("digests") or [])


@dataclasses.dataclass
class ScriptRun:
    """A stdin/stdout program over input files, as far as it got.

    ``inputs`` holds one row per input it finished - ``time_s``,
    ``peak_memory_bytes`` (the peak so far), ``digest`` - also when the
    measurement itself timed out or failed part-way.
    """

    measurement: Measurement
    inputs: list[dict]

    @property
    def digests(self) -> list[str]:
        return [row["digest"] for row in self.inputs]


def measure_script(
    label: str,
    program: str,
    inputs: list[Path],
    timeout_s: float,
    memory_limit_bytes: int | None = None,
) -> ScriptRun:
    measurement, result = run_child(
        label,
        {
            "kind": "ecco_script",
            "program": program,
            "inputs": [str(path) for path in inputs],
            "progress": True,
        },
        timeout_s,
        memory_limit_bytes,
    )
    return ScriptRun(measurement=measurement, inputs=list(result.get("inputs") or []))
