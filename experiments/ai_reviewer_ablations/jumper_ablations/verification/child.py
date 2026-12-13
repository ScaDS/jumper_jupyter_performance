"""The program cli.verify runs in a fresh process for every measurement.

    python child.py <job.json> <result.json>

Standalone on purpose - it imports nothing from the harness - so that what it
measures is the job and an interpreter, and a peak resident set read at the
end belongs to that one program the way Judge0's memory figure does.

Two job kinds, matching the two papers:

``kernelbench`` executes the notebook prefix and the original payload cell,
then the candidate cell, with ``iterations = 1`` so the payload's own loop is
cheap. It then times ``Model(*get_init_inputs())`` per call with CUDA events
and compares its outputs with the original's using ``allclose`` on fresh
random inputs - KernelBench's protocol.

``ecco`` executes the notebook prefix (which builds ``scaled_inputs``) and
then either a cell, read back through its ``answers``, or a stdin/stdout
script run once per input. That is the hand-written ECCO usecases' protocol.

The generated ECCO usecases (cli.build_ecco) never run their generator inside
a measurement: ``ecco_inputs`` writes the scaled inputs to files once, and
``ecco_cell`` / ``ecco_script`` read them back, so neither the generator's
time nor its memory is in anything measured. ``ecco_script`` reports every
input as it finishes, to a progress file the parent reads even after it had
to kill the process - which is what lets one measurement of a submission over
the first M inputs answer for every usecase that runs fewer.

Standard input and output go through ``ProgramIO``, loaded from the file
beside this one rather than imported, so that this program still depends on
nothing but the interpreter.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import resource
import sys
import time
import traceback
import zlib


def _peak_memory_bytes() -> int:
    """The peak resident set of this process's own address space.

    Not ``ru_maxrss``: on Linux it survives fork and exec, so a child of a
    parent holding 800 MB reports 800 MB however little it uses itself, and
    every measurement would be floored at cli.verify's own size. ``VmHWM``
    belongs to the address space exec created. ru_maxrss is the fallback
    where /proc is not there.
    """
    try:
        with open("/proc/self/status", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    # ru_maxrss is in kilobytes on Linux.
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def _load_program_io() -> type:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "program_io.py")
    namespace = {"__name__": "program_io"}
    with open(path, encoding="utf-8") as handle:
        code = compile(
            handle.read(),
            path,
            "exec",
        )
    exec(code, namespace)
    return namespace["ProgramIO"]


ProgramIO = _load_program_io()

_SOURCE_NUMBERS = itertools.count()


def _compile(code: str, stem: str):
    """Compile *code* as if it came from a file, and write that file.

    Code compiled from a string has no source file, and libraries that look
    for one fail where a notebook cell would not: numba's ``cache=True``,
    ``inspect.getsource``. The file goes into the working directory, which
    run_child makes a temporary one per measurement.
    """
    path = os.path.abspath(f"{stem}_{next(_SOURCE_NUMBERS)}.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(code)
    return compile(code, path, "exec")


def _execute(code: str, namespace: dict) -> None:
    exec(_compile(code, "cell"), namespace)


def _kernelbench(job: dict) -> dict:
    import torch

    device = torch.device("cuda")
    namespace: dict = {}
    _execute(job["prefix"], namespace)
    namespace["iterations"] = 1

    reference_namespace = dict(namespace)
    _execute(job["original"], reference_namespace)
    reference_class = reference_namespace["Model"]

    if job.get("candidate") is None:
        candidate_class = reference_class
    else:
        candidate_namespace = dict(namespace)
        _execute(job["candidate"], candidate_namespace)
        candidate_class = candidate_namespace.get("ModelNew") or candidate_namespace.get("Model")
        if candidate_class is None:
            return {"status": "unmeasurable", "error": "the cell defines no Model class"}

    get_inputs = namespace["get_inputs"]
    get_init_inputs = namespace["get_init_inputs"]
    seed = job["seed"]

    def build(model_class):
        torch.manual_seed(seed)
        model = model_class(*get_init_inputs()).to(device)
        if job.get("compile"):
            model = torch.compile(model)
        return model

    with torch.no_grad():
        correct = None
        if job.get("candidate") is not None:
            reference_model = build(reference_class)
            candidate_model = build(candidate_class)
            correct = True
            for trial in range(job["correctness_trials"]):
                torch.manual_seed(seed + 1 + trial)
                inputs = [tensor.to(device) for tensor in get_inputs()]
                expected = reference_model(*inputs)
                produced = candidate_model(*inputs)
                torch.cuda.synchronize()
                if produced.shape != expected.shape or not torch.allclose(
                    produced,
                    expected,
                    atol=job["atol"],
                    rtol=job["rtol"],
                ):
                    correct = False
                    break
                del inputs, expected, produced
            del reference_model, candidate_model
            torch.cuda.empty_cache()

        torch.manual_seed(seed)
        inputs = [tensor.to(device) for tensor in get_inputs()]
        model = build(candidate_class)
        for _ in range(job["warmup"]):
            model(*inputs)
        torch.cuda.synchronize()
        elapsed = []
        for _ in range(job["trials"]):
            start = torch.cuda.Event(enable_timing=True)
            end = torch.cuda.Event(enable_timing=True)
            start.record()
            model(*inputs)
            end.record()
            torch.cuda.synchronize()
            elapsed.append(start.elapsed_time(end) / 1000.0)

    return {
        "status": "ok",
        "time_s": sum(elapsed) / len(elapsed),
        "peak_memory_bytes": int(torch.cuda.max_memory_allocated(device)),
        "correct": correct,
    }


def _run_script(code: str, text: str) -> str:
    compiled = _compile(code, "solution")
    with ProgramIO(text) as program_io:
        exec(compiled, {"__name__": "__main__"})
    return program_io.output


def _ecco(job: dict) -> dict:
    # A cell is top-level code: ``if __name__ == "__main__"`` has to hold in
    # it, as it does in the kernel.
    namespace: dict = {"__name__": "__main__"}
    _execute(job["prefix"], namespace)
    scaled_inputs = namespace["scaled_inputs"]

    start = time.perf_counter()
    if job["program_kind"] == "cell":
        _execute(job["program"], namespace)
        answers = namespace.get("answers")
        # The reviewer is asked for the complete cell. One that rewrote the
        # solution and dropped the lines running it is an incomplete
        # suggestion, and fails like any other broken one.
        if answers is None:
            return {
                "status": "failed",
                "correct": False,
                "error": "incomplete cell: it defines no answers",
            }
    else:
        answers = [_run_script(job["program"], text) for text in scaled_inputs]
    elapsed = time.perf_counter() - start

    return {
        "status": "ok",
        "time_s": elapsed,
        "peak_memory_bytes": _peak_memory_bytes(),
        "answers": [str(answer).split() for answer in answers],
    }


def _digest(answer: object) -> str:
    """One answer as a token-wise fingerprint: whitespace never decides."""
    return hashlib.sha1(" ".join(str(answer).split()).encode("utf-8")).hexdigest()


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _support(job: dict) -> dict:
    namespace: dict = {"__name__": "__main__"}
    _execute(job["support"], namespace)
    return namespace


def _ecco_inputs(job: dict) -> dict:
    """Write ``generate_input(seed, step)`` for every seed below ``count``.

    When the support is a notebook prefix it has built its own
    ``scaled_inputs`` already, and those have to be the files' first ones -
    otherwise the files would not be what the sweep ran on.
    """
    namespace = _support(job)
    generate_input = namespace["generate_input"]
    os.makedirs(job["directory"], exist_ok=True)
    texts = []
    for seed in range(job["count"]):
        text = generate_input(seed, job["step"])
        path = os.path.join(job["directory"], f"input_{seed:03d}.txt")
        with open(
            f"{path}.partial",
            "w",
            encoding="utf-8",
        ) as handle:
            handle.write(text)
        os.replace(f"{path}.partial", path)
        texts.append(text)
    own = namespace.get("scaled_inputs")
    if own is not None and list(own) != texts[: len(own)]:
        return {
            "status": "failed",
            "error": "the prefix's scaled_inputs are not what its generator writes",
        }
    return {
        "status": "ok",
        "checksums": [zlib.crc32(text.encode("utf-8")) for text in texts],
    }


def _ecco_cell(job: dict) -> dict:
    """A cell over the input files, read back through its ``answers``."""
    namespace = _support(job)
    namespace["scaled_inputs"] = [_read(path) for path in job["inputs"]]
    compiled = _compile(job["program"], "cell")
    start = time.perf_counter()
    exec(compiled, namespace)
    elapsed = time.perf_counter() - start
    answers = namespace.get("answers")
    # The reviewer is asked for the complete cell. One that rewrote the
    # solution and dropped the lines running it is an incomplete suggestion,
    # and fails like any other broken one.
    if not isinstance(answers, (list, tuple)) or len(answers) != len(job["inputs"]):
        return {
            "status": "failed",
            "correct": False,
            "error": "incomplete cell: it binds no answers, one per scaled input",
        }
    return {
        "status": "ok",
        "time_s": elapsed,
        "peak_memory_bytes": _peak_memory_bytes(),
        "digests": [_digest(answer) for answer in answers],
    }


def _ecco_script(job: dict) -> dict:
    """A stdin/stdout program once per input file, reported input by input.

    The inputs read so far stay in memory, as they do in a cell that holds
    ``scaled_inputs``, so that the peaks of the two kinds compare.
    """
    compiled = _compile(job["program"], "solution")
    held = []
    rows = []
    with open(
        job["progress"],
        "a",
        encoding="utf-8",
    ) as progress:
        for path in job["inputs"]:
            held.append(_read(path))
            start = time.perf_counter()
            with ProgramIO(held[-1]) as program_io:
                exec(compiled, {"__name__": "__main__"})
            row = {
                "time_s": time.perf_counter() - start,
                "peak_memory_bytes": _peak_memory_bytes(),
                "digest": _digest(program_io.output),
            }
            progress.write(json.dumps(row) + "\n")
            progress.flush()
            rows.append(row)
    return {
        "status": "ok",
        "time_s": sum(row["time_s"] for row in rows),
        "peak_memory_bytes": rows[-1]["peak_memory_bytes"] if rows else _peak_memory_bytes(),
        "digests": [row["digest"] for row in rows],
        "inputs": rows,
    }


_KINDS = {
    "kernelbench": _kernelbench,
    "ecco": _ecco,
    "ecco_inputs": _ecco_inputs,
    "ecco_cell": _ecco_cell,
    "ecco_script": _ecco_script,
}


def main(job_path: str, result_path: str) -> None:
    # AtCoder judged ECCO's submissions on Python 3.8, which converts ints of
    # any length to and from str. Since 3.11 that stops at 4300 digits, and a
    # submission calling int() on a 2e5-digit string (p02702) would fail here
    # only. Older interpreters have no limit and no setter.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    with open(job_path) as handle:
        job = json.load(handle)
    try:
        result = _KINDS[job["kind"]](job)
    except BaseException:
        result = {"status": "failed", "error": traceback.format_exc(limit=5)[-2000:]}
    with open(result_path, "w") as handle:
        json.dump(result, handle)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
