"""Approximate signatures of a cell's results, so a variant that quietly
computes something else is not reported as a speedup.

Signatures are statistical (shape/dtype/mean/std/min/max), never exact hashes:
reordering a sum - which is what vectorising *does* - changes the last bits of a
float, so byte equality would flag every honest optimization as wrong.

A list or tuple of strings is the exception: it is what a program that prints
its answers leaves behind (the ECCO payload cells collect one output per
input in ``answers``), and text has no rounding to forgive. It is compared
exactly, token by token, so that only whitespace may differ - the same rule
the ECCO calibration applies to the slow and fast programs.

A list or tuple of numbers - per-episode rewards, a loss curve - is summarised
like an array of its length, and a torch module by the statistics of all its
floating-point parameters and buffers together, so a training cell is verified
by the model it trained rather than only by the constants it set.

A value this cannot summarise - a dict, an object, a list of anything else -
has no signature at all, and a cell whose result is one of those is verified
by whatever else it binds.

Tolerances come in two parts. A relative floor absorbs what reordering the
arithmetic does to the last bits, wider for single and half precision. On top
of it, a noise band: the original is measured several times, and each
statistic may drift by ``k`` times the spread those runs showed among
themselves - a stochastic cell is held to how much it disagrees with itself,
not to the exact value one replay happened to draw.
"""
import ast
import hashlib
import json
import math
import numbers

REL_TOL = 1e-6

# The floor for values held in single or half precision. Reordering a float32
# reduction moves it by far more than 1e-6, and a band drawn from a few runs
# can be zero when they happened to agree, so this is what keeps an honest
# vectorisation of a float32 cell from reading as a wrong answer.
LOW_PRECISION_REL_TOL = 1e-3

_LOW_PRECISION_DTYPES = ("float16", "bfloat16", "float32", "half")

_STATS = ("mean", "std", "min", "max")

MATCH = "match"
DIFFERS = "differs"
UNVERIFIED = "unverified"


def assigned_names(code: str) -> list[str]:
    """Top-level names *code* assigns, in source order."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
            targets = [node.target]
        else:
            continue
        for target in targets:
            names.extend(_target_names(target))
    return list(dict.fromkeys(names))


def _target_names(target) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        names = []
        for element in target.elts:
            names.extend(_target_names(element))
        return names
    # x.attr = ... / x[i] = ... bind nothing new
    return []


def fingerprint(value) -> dict | None:
    """Statistical signature of *value*, or None when it cannot be summarised."""
    if value is None or isinstance(value, bool):
        return {"kind": "scalar", "value": value}
    if isinstance(value, (int, float)):
        return {"kind": "scalar", "value": float(value)}
    if isinstance(value, str):
        return {"kind": "text", "len": len(value)}
    if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
        return _text_sequence_fingerprint(value)
    if isinstance(value, (list, tuple)) and value and all(_is_number(item) for item in value):
        return _number_sequence_fingerprint(value)
    if _is_torch_module(value):
        return _module_fingerprint(value)
    if hasattr(value, "columns") and hasattr(value, "shape"):
        return {
            "kind": "frame",
            "shape": list(value.shape),
            "columns": [str(column) for column in value.columns][:50],
        }
    return _array_fingerprint(value)


def _text_sequence_fingerprint(items) -> dict:
    """Length and digest of *items*, each reduced to its whitespace-separated
    tokens: a trailing newline or a different separator is not a wrong answer."""
    digest = hashlib.sha1()
    for item in items:
        digest.update(" ".join(item.split()).encode("utf-8"))
        digest.update(b"\0")
    return {"kind": "text_sequence", "len": len(items), "sha1": digest.hexdigest()}


def _is_number(item) -> bool:
    """A real number that is not a bool: what a list of results is made of."""
    return isinstance(item, numbers.Real) and not isinstance(item, bool)


def _number_sequence_fingerprint(items) -> dict:
    """Summarise a list of numbers as an array of its length would be."""
    values = [float(item) for item in items]
    count = len(values)
    mean = math.fsum(values) / count
    variance = math.fsum((value - mean) ** 2 for value in values) / count
    return {
        "kind": "array",
        "shape": [count],
        "dtype": "list",
        "mean": mean,
        "std": math.sqrt(variance),
        "min": min(values),
        "max": max(values),
    }


def _is_torch_module(value) -> bool:
    """Duck-typed, so nothing here imports torch for a cell that never used it."""
    return (
        callable(getattr(value, "state_dict", None))
        and callable(getattr(value, "parameters", None))
        and type(value).__module__.split(".")[0] != "builtins"
    )


def _module_fingerprint(value) -> dict | None:
    """All floating-point parameters and buffers of a module, as one array.

    The weights are what a training cell produces; the module object itself
    has no signature, and without this a cell that trains a model would be
    verified by its learning rate alone.
    """
    tensors = [
        tensor
        for tensor in value.state_dict().values()
        if getattr(tensor, "is_floating_point", lambda: False)()
    ]
    if not tensors:
        return None
    count = 0
    total = 0.0
    squares = 0.0
    low = math.inf
    high = -math.inf
    for tensor in tensors:
        flat = tensor.detach().double().reshape(-1)
        if flat.numel() == 0:
            continue
        count += int(flat.numel())
        total += float(flat.sum())
        squares += float((flat * flat).sum())
        low = min(low, float(flat.min()))
        high = max(high, float(flat.max()))
    if count == 0:
        return None
    mean = total / count
    return {
        "kind": "array",
        "shape": [count],
        "dtype": str(tensors[0].dtype),
        "mean": mean,
        "std": math.sqrt(max(squares / count - mean * mean, 0.0)),
        "min": low,
        "max": high,
    }


def _array_fingerprint(value) -> dict | None:
    """Summarise anything array-shaped: numpy, cupy, torch, ..."""
    shape = getattr(value, "shape", None)
    if shape is None:
        return None
    base = {
        "kind": "array",
        "shape": [int(dimension) for dimension in shape],
        "dtype": str(getattr(value, "dtype", "")),
    }
    try:
        base.update(
            mean=float(value.mean()),
            std=float(value.std()),
            min=float(value.min()),
            max=float(value.max()),
        )
    except Exception:
        # Non-numeric or exotic array: shape and dtype still catch a variant
        # that silently processed fewer elements.
        pass
    return base


def capture(names: list[str], namespace: dict) -> dict:
    """Fingerprint each of *names* present in *namespace*."""
    captured = {}
    for name in names:
        if name not in namespace:
            continue
        try:
            captured[name] = fingerprint(namespace[name])
        except Exception:
            captured[name] = None
    return captured


def dump(names: list[str], namespace: dict, path: str) -> None:
    """Write fingerprints of *names* to *path*; called from the replay script."""
    with open(path, "w") as handle:
        json.dump(capture(names, namespace), handle)


def load(path: str) -> dict:
    with open(path) as handle:
        return json.load(handle)


def compare(
    baseline: dict | None,
    variant: dict | None,
    rel_tol: float = REL_TOL,
    spread: dict | None = None,
    k: float = 0.0,
) -> str:
    """Compare two fingerprints: MATCH, DIFFERS or UNVERIFIED.

    *spread* is how far each statistic of *baseline* moved across the runs it
    was drawn from (see :func:`reference_from`); a statistic of *variant* may
    sit up to *k* times that far from it on top of the relative floor.
    """
    if not baseline or not variant:
        return UNVERIFIED
    if baseline.get("kind") != variant.get("kind"):
        return DIFFERS

    spread = spread or {}
    kind = baseline["kind"]
    if kind == "scalar":
        return _compare_numbers(
            baseline["value"],
            variant["value"],
            rel_tol,
            k * spread.get("value", 0.0),
        )
    if kind == "text":
        return MATCH if baseline["len"] == variant["len"] else DIFFERS
    if kind == "text_sequence":
        same = baseline["len"] == variant["len"] and baseline["sha1"] == variant["sha1"]
        return MATCH if same else DIFFERS
    if kind == "frame":
        same = (
            baseline["shape"] == variant["shape"]
            and baseline["columns"] == variant["columns"]
        )
        return MATCH if same else DIFFERS
    return _compare_arrays(baseline, variant, rel_tol, spread, k)


def _compare_numbers(baseline, variant, rel_tol: float, abs_tol: float = 0.0) -> str:
    if isinstance(baseline, bool) or baseline is None or isinstance(variant, bool) or variant is None:
        return MATCH if baseline == variant else DIFFERS
    if math.isnan(baseline) and math.isnan(variant):
        return MATCH
    close = math.isclose(baseline, variant, rel_tol=rel_tol, abs_tol=abs_tol)
    return MATCH if close else DIFFERS


def _compare_arrays(
    baseline: dict,
    variant: dict,
    rel_tol: float,
    spread: dict,
    k: float,
) -> str:
    if baseline["shape"] != variant["shape"]:
        return DIFFERS
    if not all(stat in baseline and stat in variant for stat in _STATS):
        # Shape matched but the values were never summarised.
        return UNVERIFIED
    for stat in _STATS:
        allowed = k * spread.get(stat, 0.0)
        if _compare_numbers(baseline[stat], variant[stat], rel_tol, allowed) == DIFFERS:
            return DIFFERS
    return MATCH


def is_low_precision(print_: dict | None) -> bool:
    """Whether *print_* summarises single- or half-precision values."""
    dtype = str((print_ or {}).get("dtype", ""))
    return any(name in dtype for name in _LOW_PRECISION_DTYPES)


def reference_from(runs: list[dict]) -> tuple[dict, dict, list[str]]:
    """Fold the fingerprints of several runs of one cell into one reference.

    Returns ``(center, spread, unstable)``. *center* is a fingerprint per name
    whose statistics are the mean over the runs; *spread* holds, per name, how
    far each statistic ranged (max - min) across them - zero for a cell that
    repeats itself exactly. A name whose structure changed from run to run - a
    shape, a dtype, a text, a frame's columns - has no stable value to hold a
    variant to; it is listed in *unstable* and left out of *center*, so it
    neither verifies nor condemns anything.
    """
    runs = [run or {} for run in runs]
    if not runs:
        return {}, {}, []
    if len(runs) == 1:
        return dict(runs[0]), {}, []

    center: dict = {}
    spread: dict = {}
    unstable: list[str] = []
    for name, first in runs[0].items():
        prints = [run.get(name) for run in runs]
        if not first:
            center[name] = first
            continue
        if any(not print_ for print_ in prints):
            unstable.append(name)
            continue
        folded = _fold(prints)
        if folded is None:
            unstable.append(name)
            continue
        center[name], spread[name] = folded
    return center, spread, unstable


def _fold(prints: list[dict]) -> tuple[dict, dict] | None:
    """Center and per-statistic spread of one name's fingerprints, or None."""
    first = prints[0]
    kind = first.get("kind")
    if any(print_.get("kind") != kind for print_ in prints):
        return None

    if kind == "scalar":
        values = [print_["value"] for print_ in prints]
        if not all(_is_number(value) for value in values):
            return (first, {}) if all(value == values[0] for value in values) else None
        finite = [value for value in values if not math.isnan(value)]
        if len(finite) != len(values):
            return (first, {}) if not finite else None
        return (
            {**first, "value": math.fsum(values) / len(values)},
            {"value": max(values) - min(values)},
        )

    if kind == "array":
        if any(
            print_.get("shape") != first.get("shape")
            or print_.get("dtype") != first.get("dtype")
            for print_ in prints
        ):
            return None
        if not all(stat in print_ for print_ in prints for stat in _STATS):
            return first, {}
        center = dict(first)
        ranges = {}
        for stat in _STATS:
            values = [print_[stat] for print_ in prints]
            center[stat] = math.fsum(values) / len(values)
            ranges[stat] = max(values) - min(values)
        return center, ranges

    # Text, text sequences and frames have no statistic to average: they are
    # either the same every time or not something a variant can be held to.
    return (first, {}) if all(print_ == first for print_ in prints) else None


def describe_divergence(baseline: dict, variant: dict, names: list[str]) -> str:
    """Explain how a variant's results drifted, in terms a model can act on."""
    lines = [
        "Your rewrite ran without error, but it no longer computes the same "
        "result as the original.",
        "",
        "These are statistical signatures of the values each version left behind. "
        "They are compared with a tolerance, so a small floating-point difference "
        "from reordering arithmetic would have passed - this did not:",
    ]
    for name in names:
        lines.append(f"  {name}:")
        lines.append(f"    original: {_describe(baseline.get(name))}")
        lines.append(f"    yours:    {_describe(variant.get(name))}")
    return "\n".join(lines)


def _describe(print_: dict | None) -> str:
    if not print_:
        return "not produced"
    kind = print_.get("kind")
    if kind == "scalar":
        return f"{print_['value']}"
    if kind == "text":
        return f"text of {print_['len']} chars"
    if kind == "text_sequence":
        return f"{print_['len']} strings, sha1 {print_['sha1'][:12]}"
    if kind == "frame":
        return f"dataframe {print_['shape']}, columns {print_['columns']}"
    stats = " ".join(
        f"{stat}={print_[stat]}" for stat in ("mean", "std", "min", "max") if stat in print_
    )
    return f"array shape={print_['shape']} dtype={print_['dtype']}{f' {stats}' if stats else ''}"


def compare_all(
    baseline: dict,
    variant: dict,
    rel_tol: float = REL_TOL,
    spread: dict | None = None,
    k: float = 0.0,
    low_precision_rel_tol: float | None = None,
) -> tuple[str, list[str], list[str]]:
    """Verdict over every captured name, the names that diverged, and the
    names the variant no longer binds at all.

    Three outcomes have to stay apart, and two of them used to arrive here as
    one. A name with no baseline signature (``None`` - a function, a handle)
    carries no verification signal, so it is skipped rather than dragging an
    otherwise-verified result down. A name the variant never bound is
    something else entirely: the rewrite stopped producing something the
    original produced. It is reported as *missing*, and it still keeps the
    verdict out of MATCH - a rewrite that dropped the cell's output while
    keeping a constant must never read as correct - but it is no longer
    indistinguishable from "nothing here could be compared". The difference
    is the whole diagnosis: a missing ``answers`` is a broken rewrite, a
    missing ``MOD`` is a constant that moved inside a function.

    *spread* and *k* widen each name's tolerance by the noise its baseline
    showed (see :func:`reference_from`); *low_precision_rel_tol*, when given,
    replaces *rel_tol* for names held in single or half precision.
    """
    if not baseline:
        return UNVERIFIED, [], []

    spread = spread or {}
    differing: list[str] = []
    missing: list[str] = []
    verdict = MATCH
    compared = 0
    for name, expected in baseline.items():
        if not expected:
            continue  # unsummarisable baseline value: no signal, do not poison
        if name not in variant:
            missing.append(name)
            continue
        compared += 1
        tolerance = rel_tol
        if low_precision_rel_tol is not None and is_low_precision(expected):
            tolerance = max(rel_tol, low_precision_rel_tol)
        result = compare(expected, variant[name], tolerance, spread.get(name), k)
        if result == DIFFERS:
            differing.append(name)
        elif result == UNVERIFIED and verdict == MATCH:
            verdict = UNVERIFIED
    if differing:
        return DIFFERS, differing, missing
    if missing or compared == 0:
        return UNVERIFIED, [], missing
    return verdict, [], missing


def describe_missing_results(names: list[str]) -> str:
    """Tell the model it dropped the cell's result, in terms it can act on.

    Separate from :func:`describe_divergence` because the failure is different:
    nothing was computed wrongly, nothing was computed at all. A rewrite that
    defines a faster function and never calls it hits this, and left to the
    divergence wording it would be asked to fix arithmetic that is fine.
    """
    listed = ", ".join(names)
    verb = "is" if len(names) == 1 else "are"
    return (
        "Your rewrite ran without error, but it no longer produces the "
        f"result of the cell: {listed} {verb} not bound when the cell "
        "finishes.\n\n"
        "The cell under review computes this at its top level, and whatever "
        "runs after it reads it from there. A faster function is only half of "
        "the rewrite: it has to be called, and its result assigned to the same "
        f"name ({listed}), at the top level of the cell."
    )
