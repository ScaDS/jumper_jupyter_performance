"""cli.build_ecco's pieces, and one toy problem through build and verify.

The toy problem - print the sum of N numbers - has a slow program that loops
and a fast one that calls ``sum``, a generator whose steps halve N, and two
"submissions". Small windows keep the calibration to seconds.
"""

from __future__ import annotations

import json
import sys
import zipfile

import pytest

from jumper_ablations.ecco.assemble import assemble
from jumper_ablations.ecco.calibrate import (
    DISAGREE,
    TESTS_SLOW,
    WINDOW_MISSED,
    WRAP_FAILED,
    CalibrationSettings,
    Calibrator,
    Pin,
    ValidationSettings,
    validate_problem,
)
from jumper_ablations.ecco.dataset import TESTS_FILE, Pair, ProblemTest, problem_tests
from jumper_ablations.ecco.generators import Generator, available_problems, load_generator
from jumper_ablations.ecco.wrap import (
    WrapError,
    harness_source,
    indent,
    payload_source,
    rename_bound_names,
)
from jumper_ablations.usecases.registry import discover_usecases
from jumper_ablations.verification.generated import GeneratedEcco
from jumper_ablations.verification.measure import notebook_parts
from jumper_ablations.verification.population import Population, PopulationEntry, spectrum_for
from jumper_ablations.verification.scaled_inputs import binds_inputs
from jumper_ablations.verification.schema import STATUS_FAILED, STATUS_OK, STATUS_TIMEOUT

TOY_GENERATOR = '''"""Toy: the sum of N numbers; N halves with every step."""

import random

STEPS = 8


def generate_input(seed: int, step: int) -> str:
    rng = random.Random(seed)
    length = 400000 >> step
    values = [rng.randint(-10**6, 10**6) for _ in range(length)]
    return f"{length}\\n" + " ".join(map(str, values)) + "\\n"
'''
SLOW = (
    "n = int(input())\n"
    "values = list(map(int, input().split()))\n"
    "total = 0\n"
    "for value in values:\n"
    "    for _ in range(3):\n"
    "        total += value\n"
    "print(total // 3)\n"
)
FAST = "import sys\nsys.stdin.readline()\nprint(sum(map(int, sys.stdin.readline().split())))\n"
WRONG = SLOW.replace("print(total // 3)", "print(total // 3 + 1)")
TESTS = [
    ProblemTest(
        name="public.1",
        input="3\n1 2 3\n",
        output="6\n",
    ),
    ProblemTest(
        name="generated.1",
        input="2\n-5 5\n",
        output="0\n",
    ),
]
CALIBRATION = CalibrationSettings(
    min_seconds=0.2,
    max_seconds=1.0,
    aim_seconds=0.3,
    max_count=50,
    timeout_factor=3.0,
    memory_limit_bytes=2 * 2**30,
    test_timeout_s=30.0,
    test_kinds=("public", "generated"),
)
VALIDATION = ValidationSettings(
    sample_submissions=5,
    sample_seed=0,
    agreement=0.9,
    minimum_finished=2,
    minimum_inputs=2,
    parallel=2,
)


def _run(source: str, namespace: dict | None = None) -> dict:
    namespace = {"__name__": "__main__"} if namespace is None else namespace
    code = compile(
        source,
        "<test>",
        "exec",
    )
    exec(code, namespace)
    return namespace


@pytest.fixture
def harness() -> dict:
    return _run(harness_source())


@pytest.mark.parametrize(
    "program",
    [
        "a, b = map(int, input().split())\nprint(a + b)",
        "import sys\ninput = sys.stdin.readline\na, b = map(int, input().split())\nprint(a + b)",
        "import sys\na, b = map(int, sys.stdin.buffer.readline().split())\n"
        "sys.stdout.buffer.write(str(a + b).encode())",
        "a, b = map(int, open(0).read().split())\nprint(a + b)",
        "import io, os\n"
        "data = io.BytesIO(os.read(0, os.fstat(0).st_size)).read()\n"
        "print(sum(map(int, data.split())))",
        "import threading\ndef main():\n    print(sum(map(int, input().split())))\n"
        "threading.Thread(target=main).start()",
        "a, b = map(int, input().split())\nprint(a + b)\nexit()\nprint('never')",
    ],
)
def test_program_io_feeds_every_stdin_idiom(harness, program):
    payload = payload_source(program)
    harness["scaled_inputs"] = ["2 3\n", "10 20\n"]
    streams = (sys.stdin, sys.stdout)
    _run(payload, harness)
    assert [answer.split() for answer in harness["answers"]] == [["5"], ["30"]]
    assert (sys.stdin, sys.stdout) == streams


def test_indent_leaves_multiline_strings_alone():
    program = 'text = """a\n  b\n"""\nprint(text)'
    assert indent(program, "    ") == '    text = """a\n  b\n"""\n    print(text)'


def test_payload_keeps_module_level_meaning(harness):
    program = (
        "count = 0\n"
        "def bump():\n"
        "    global count\n"
        "    count += int(input())\n"
        "if __name__ == '__main__':\n"
        "    bump()\n"
        "    print(count)\n"
    )
    harness["scaled_inputs"] = ["4\n", "7\n"]
    _run(payload_source(program), harness)
    assert [answer.strip() for answer in harness["answers"]] == ["4", "7"]


def test_tab_indented_program_gets_tabs(harness):
    program = "for i in range(2):\n\tprint(i)\n"
    payload = payload_source(program)
    assert "\twith ProgramIO" in payload
    harness["scaled_inputs"] = [""]
    _run(payload, harness)
    assert harness["answers"][0].split() == ["0", "1"]


@pytest.mark.parametrize("program", ["answers = 1\nprint(answers)", "def io():\n    pass"])
def test_programs_binding_harness_names_are_refused(program):
    with pytest.raises(WrapError):
        payload_source(program)


def test_import_of_the_same_module_is_not_a_clash():
    payload_source("import os\nimport sys\nprint(os.sep, sys.maxsize)")


def test_a_renamed_builtin_runs_every_input_of_the_cell(harness):
    # As p03386 row 266: list() is called, then list is rebound, and the
    # second input in the same namespace would call the list it left behind.
    program = (
        "a, b = list(map(int, input().split()))\n"
        "list = [i for i in range(a, b + 1)]  # list\n"
        "print(list[-1])\n"
    )
    renamed = rename_bound_names(program, {"list": "numbers"})
    assert renamed == (
        "a, b = list(map(int, input().split()))\n"
        "numbers = [i for i in range(a, b + 1)]  # list\n"
        "print(numbers[-1])\n"
    )
    harness["scaled_inputs"] = ["1 3\n", "2 5\n"]
    _run(payload_source(renamed), harness)
    assert [answer.strip() for answer in harness["answers"]] == ["3", "5"]


def test_a_renamed_harness_name_can_be_wrapped():
    program = "answers = []\nanswers.append(1)\nprint(len(answers))"
    with pytest.raises(WrapError):
        payload_source(program)
    payload_source(rename_bound_names(program, {"answers": "found"}))


@pytest.mark.parametrize(
    "program, names",
    [
        ("found = 1\nanswers = 2\nprint(answers, found)", {"answers": "found"}),
        ("def show():\n    print(answers)\nanswers = 1\nshow()", {"answers": "found"}),
        ("def answers():\n    pass", {"answers": "found"}),
        ("print(answers)", {"answers": "found"}),
    ],
)
def test_a_rename_that_order_cannot_decide_is_refused(program, names):
    with pytest.raises(WrapError):
        rename_bound_names(program, names)


def test_shipped_generators_honour_the_contract():
    assert available_problems()
    for problem in available_problems():
        generator = load_generator(problem)
        namespace = _run(generator.source, {})
        generate_input = namespace["generate_input"]
        assert generator.steps >= 1
        smallest = generate_input(0, generator.steps - 1)
        assert smallest == generate_input(0, generator.steps - 1)
        assert smallest != generate_input(1, generator.steps - 1)
        assert "from __future__" not in generator.source


def test_inputs_cell_is_recognised():
    assert binds_inputs(
        "STEP = 1\nscaled_inputs = [generate_input(seed, STEP) for seed in range(2)]"
    )
    assert not binds_inputs("print(scaled_inputs)")


def test_spectrum_reads_its_share_and_censors():
    population = Population(
        problem="p0",
        step=0,
        inputs=3,
        timeout_s=60.0,
        entries=[
            PopulationEntry(
                submission="done",
                status=STATUS_OK,
                seconds=[1.0, 2.0, 3.0],
                peak_memory_bytes=[10, 20, 30],
                digests=["a", "b", "c"],
            ),
            PopulationEntry(
                submission="cut",
                status=STATUS_TIMEOUT,
                seconds=[5.0],
                peak_memory_bytes=[50],
                digests=["a"],
            ),
            PopulationEntry(
                submission="crashed",
                status=STATUS_FAILED,
                error="boom",
            ),
        ],
    )
    one = spectrum_for(
        population,
        1,
        ["a"],
    )
    assert [(entry.status, entry.time_s, entry.correct) for entry in one] == [
        (STATUS_OK, 1.0, True),
        (STATUS_OK, 5.0, True),
        (STATUS_FAILED, None, None),
    ]
    two = spectrum_for(
        population,
        2,
        ["a", "x"],
    )
    assert (two[0].time_s, two[0].peak_memory_bytes, two[0].correct) == (3.0, 20, False)
    assert two[1].status == STATUS_TIMEOUT


@pytest.fixture
def toy(tmp_path):
    generator = Generator(
        problem="p99999",
        source=TOY_GENERATOR,
        steps=8,
    )
    calibrator = Calibrator(
        generator,
        tmp_path / "build" / "p99999",
        CALIBRATION,
    )
    return generator, calibrator


def test_calibration_lands_in_the_window(toy):
    generator, calibrator = toy
    result = calibrator.calibrate(
        Pair(
            row=1,
            problem="p99999",
            slow=SLOW,
            fast=FAST,
        ),
        TESTS,
    )
    assert result.included, (result.reason, result.detail, result.probes)
    assert CALIBRATION.min_seconds <= result.slow_seconds <= CALIBRATION.max_seconds
    assert result.tests == {"slow": "2/2", "fast": "2/2"}
    assert len(result.expected) == result.count


def test_a_pin_replaces_the_probe(toy):
    # Timing-free: one input of the smallest step takes milliseconds, far
    # below the window, so the pin is measured and refused, never probed.
    _generator, calibrator = toy
    pair = Pair(
        row=5,
        problem="p99999",
        slow=SLOW,
        fast=FAST,
    )
    pin = Pin(
        step=7,
        count=1,
        why="one input of the smallest step",
    )
    pinned = calibrator.calibrate(
        pair,
        TESTS,
        pin,
    )
    assert (pinned.reason, pinned.pinned, pinned.probes) == (WINDOW_MISSED, pin, [])
    assert pinned.detail.startswith("pinned step 7, 1 inputs"), pinned.detail
    outside = calibrator.calibrate(
        pair,
        TESTS,
        Pin(
            step=99,
            count=1,
            why="past the generator's last step",
        ),
    )
    assert outside.reason == WINDOW_MISSED
    assert "pin out of range" in outside.detail


def test_problem_tests_keep_the_kinds_asked_for(tmp_path):
    with zipfile.ZipFile(tmp_path / TESTS_FILE, "w") as archive:
        for kind in ("public", "generated"):
            archive.writestr(f"codenet/{kind}_test_cases/p00001/input.0.txt", f"{kind} in\n")
            archive.writestr(f"codenet/{kind}_test_cases/p00001/output.0.txt", f"{kind} out\n")
    assert [test.name for test in problem_tests(tmp_path, "p00001")] == [
        "public.0",
        "generated.0",
    ]
    assert [
        test.name
        for test in problem_tests(
            tmp_path,
            "p00001",
            ("public",),
        )
    ] == ["public.0"]


def test_calibration_leaves_out_what_it_cannot_trust(toy):
    _generator, calibrator = toy
    wrong = calibrator.calibrate(
        Pair(
            row=2,
            problem="p99999",
            slow=WRONG,
            fast=FAST,
        ),
        TESTS,
    )
    assert wrong.reason == TESTS_SLOW
    clash = calibrator.calibrate(
        Pair(
            row=3,
            problem="p99999",
            slow="answers = 0\n" + SLOW,
            fast=FAST,
        ),
        TESTS,
    )
    assert clash.reason == WRAP_FAILED
    # Right on the tests, wrong on large inputs only.
    late = SLOW.replace("print(total // 3)", "print(total // 3 + (n > 1000))")
    disagreeing = calibrator.calibrate(
        Pair(
            row=4,
            problem="p99999",
            slow=late,
            fast=FAST,
        ),
        TESTS,
    )
    assert disagreeing.reason == DISAGREE


def test_build_and_verify_one_toy_pair(toy, tmp_path):
    generator, calibrator = toy
    pair = Pair(
        row=7,
        problem="p99999",
        slow=SLOW,
        fast=FAST,
    )
    result = calibrator.calibrate(pair, TESTS)
    assert result.included, (result.reason, result.detail)

    usecases_root = tmp_path / "usecases_on_project_filesystem"
    submissions = usecases_root / "p99999" / "submissions"
    submissions.mkdir(parents=True)
    (submissions / "s1.py").write_text(FAST)
    (submissions / "s2.py").write_text(SLOW)
    (submissions / "s3.py").write_text(WRONG)
    checks = validate_problem(
        calibrator,
        [result],
        {7: FAST},
        sorted(submissions.glob("*.py")),
        VALIDATION,
    )
    assert checks[0].passed is False and checks[0].agreeing == 2 and checks[0].finished == 3
    # Two of three agreeing is below 0.9: the step is suspect, and so the pair.
    assert not result.included
    result.status, result.reason, result.detail = "included", "", ""

    library = tmp_path / "library"
    library.mkdir()
    identifiers = assemble(
        [pair],
        {7: result},
        {"p99999": generator},
        {"p99999": TESTS},
        usecases_root,
        tmp_path / "suite.yaml",
        library / "ecco_edit",
        "ecco_edit",
        60.0,
        2,
    )
    assert identifiers == ["ecco_edit/p99999/row_7"]
    assert (usecases_root / "pairs.csv").read_text().splitlines()[1].startswith("7,p99999,included")

    usecase = discover_usecases(library)["ecco_edit/p99999/row_7"]
    generated = GeneratedEcco(tmp_path / "run", [usecase])
    references = generated.references(usecase)
    assert references.entries["original"].correct is True
    assert references.entries["human_fast"].correct is True
    assert sorted(entry.correct for entry in references.population) == [False, True, True]

    _prefix, payload = notebook_parts(usecase)
    assert payload == payload_source(SLOW)
    tripled = SLOW.replace(
        "    for _ in range(3):\n        total += value\n",
        "    total += 3 * value\n",
    )
    rewrite = payload_source(tripled)
    assert generated.suggestion(
        usecase,
        "1",
        rewrite,
        references,
    ).correct is True
    whole = "answers = [str(sum(map(int, text.split()[1:]))) for text in scaled_inputs]"
    assert generated.suggestion(
        usecase,
        "2",
        whole,
        references,
    ).correct is True
    wrong = generated.suggestion(
        usecase,
        "3",
        payload_source(WRONG),
        references,
    )
    assert wrong.ok and wrong.correct is False
    manifest = json.loads(json.dumps(usecase.manifest.model_dump()))
    assert manifest["verification"]["inputs_count"] == result.count
