"""Calibrating ECCO pairs: where each slow program runs for ten to twenty seconds.

Two knobs, in this order:

1. **step** - how large one input is. Probed from the generator's smallest
   step upwards on seed 0, each probe roughly twice the last, until the next
   one would leave the window; the largest step that stays in it wins, so the
   time goes into the algorithm rather than into repetitions.
2. **count** - how many inputs the payload runs. One when a single input
   already takes ``min_seconds``; otherwise enough to reach ``aim_seconds``,
   which lands the total between ``min_seconds`` and ``max_seconds``.

Then the whole payload is measured once more over its ``count`` inputs and
``count`` corrected from what it actually took, because seeds differ. The
fast program runs over the same inputs; its answers are the expected ones,
and the slow program has to agree with them.

Before any of that the pair has to pass the problem's tests of
``test_kinds`` - slow program through the payload cell, fast program as a
script. Accepted submissions pass the statement's own examples, so a failure
there is the wrapper's, or an answer that has more than one right spelling,
and the pair is left out instead of measured wrongly. ECCO's generated tests
are not among them by default: they break the statement's constraints often
enough (leading zeros, values past the bounds) that accepted fast programs
fail them, and the scaled inputs and the CodeNet sample judge correctness
on valid inputs anyway.

A pair the probe cannot size can be pinned (``Pin``): a step and a count
chosen by hand from per-seed measurements, then measured and checked exactly
as a probed pair is. The probe sizes on seed 0 alone and corrects ``count``
a few rounds at most, so a pair whose time depends on the branch a seed
takes, or whose seeds spread wider than those rounds absorb, falls out of it
although some step and count land in the window.

Per problem and step, the inputs are judged by a sample of accepted CodeNet
submissions (``validate_problem``): on a valid input they agree with the fast
program, and a step on which they do not is a generator that wrote something
outside the constraints.

Every pair left out carries one reason, so the table of 794 rows says what
the benchmark lost and why.
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
import math
import random
import socket
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from jumper_ablations.ecco.dataset import Pair, ProblemTest
from jumper_ablations.ecco.generators import Generator
from jumper_ablations.ecco.wrap import WrapError, payload_source, support_source
from jumper_ablations.verification.population import measure_population
from jumper_ablations.verification.scaled_inputs import (
    answer_digest,
    input_paths,
    inputs_checksum,
    measure_cell,
    measure_script,
    read_inputs,
    write_inputs,
)
from jumper_ablations.verification.schema import STATUS_TIMEOUT, Measurement

INCLUDED = "included"
EXCLUDED = "excluded"

# Why a pair is left out, one reason each.
NO_GENERATOR = "no_generator"
WRAP_FAILED = "wrap_failed"
TESTS_SLOW = "tests_failed_slow"
TESTS_FAST = "tests_failed_fast"
TOO_SLOW = "too_slow_at_smallest_step"
TOO_FAST = "too_fast_at_largest_step"
WINDOW_MISSED = "window_missed"
SLOW_FAILED = "slow_failed"
FAST_FAILED = "fast_failed"
DISAGREE = "slow_fast_disagree"
FAST_DIFFERS = "fast_differs_from_problem"
GENERATOR_SUSPECT = "generator_suspect"

# Writing a step's inputs is the generator's work, not a measurement.
GENERATION_TIMEOUT_S = 1800.0
# The probe before the window is known: a few correction rounds at most.
CORRECTION_ROUNDS = 4


@dataclasses.dataclass(frozen=True)
class CalibrationSettings:
    min_seconds: float
    max_seconds: float
    aim_seconds: float
    max_count: int
    timeout_factor: float
    memory_limit_bytes: int
    test_timeout_s: float
    # Which of ECCO's tests a pair has to pass: "public", "generated".
    test_kinds: tuple[str, ...]

    @property
    def run_timeout_s(self) -> float:
        return self.max_seconds * self.timeout_factor

    @property
    def digest(self) -> str:
        """Names these settings in every result, so a changed window recalibrates."""
        payload = json.dumps(dataclasses.asdict(self), sort_keys=True)
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]

    def count_for(self, seconds: float) -> int:
        if seconds >= self.min_seconds:
            return 1
        return math.ceil(self.aim_seconds / max(seconds, 1e-6))


@dataclasses.dataclass(frozen=True)
class ValidationSettings:
    sample_submissions: int
    sample_seed: int
    agreement: float
    minimum_finished: int
    minimum_inputs: int
    parallel: int


class Probe(BaseModel):
    step: int
    status: str
    seconds: float | None = None


class Pin(BaseModel):
    """A step and count chosen by hand, and why the probe could not."""

    step: int
    count: int
    why: str


class Rename(BaseModel):
    """Names of the slow program renamed by hand, old to new, and why."""

    names: dict[str, str]
    why: str


class PairCalibration(BaseModel):
    """One pair's build, what ``pairs/row_<row>.json`` holds."""

    row: int
    problem: str
    status: Literal["included", "excluded"] = INCLUDED
    reason: str = ""
    detail: str = ""
    generator: str = ""
    settings: str = ""
    step: int | None = None
    count: int | None = None
    slow_seconds: float | None = None
    slow_peak_memory_bytes: int | None = None
    fast_seconds: float | None = None
    fast_peak_memory_bytes: int | None = None
    input_checksum: int | None = None
    # The fast program's answer to each of the first ``count`` inputs.
    expected: list[str] = Field(default_factory=list)
    probes: list[Probe] = Field(default_factory=list)
    # Set when step and count came from a pin rather than from the probe.
    pinned: Pin | None = None
    # Set when the slow program measured is ECCO's with names renamed.
    renamed: Rename | None = None
    # Passed out of run, over the tests of the settings' test_kinds.
    tests: dict[str, str] = Field(default_factory=dict)
    node: str = ""
    measured_at: str = ""

    def exclude(self, reason: str, detail: str = "") -> "PairCalibration":
        self.status = EXCLUDED
        self.reason = reason
        self.detail = detail[-1000:]
        return self

    @property
    def included(self) -> bool:
        return self.status == INCLUDED


class StepCheck(BaseModel):
    """One step's inputs, judged by a sample of accepted submissions."""

    step: int
    inputs: int
    distinct_answers: int = 0
    sampled: int = 0
    finished: int = 0
    agreeing: int = 0
    # None: too few submissions finished to say.
    passed: bool | None = None
    detail: str = ""


class ProblemReport(BaseModel):
    """What ``problem.json`` holds."""

    problem: str
    generator: str = ""
    steps: int = 0
    pairs: int = 0
    included: int = 0
    submissions: int = 0
    step_checks: list[StepCheck] = Field(default_factory=list)


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Calibrator:
    """Calibrates the pairs of one problem against its generator."""

    def __init__(
        self,
        generator: Generator,
        problem_directory: Path,
        settings: CalibrationSettings,
    ):
        self.generator = generator
        self.settings = settings
        self.support = support_source(generator)
        self.inputs_directory = Path(problem_directory) / "inputs" / generator.digest

    def inputs(self, step: int, count: int) -> list[Path]:
        return write_inputs(
            self.support,
            step,
            count,
            self.inputs_directory / f"step_{step}",
            GENERATION_TIMEOUT_S,
        )

    def _tests(
        self,
        payload: str,
        fast: str,
        tests: list[ProblemTest],
        result: PairCalibration,
    ) -> str | None:
        """The failing side's reason, or None when both pass every test."""
        expected = [answer_digest(test.output) for test in tests]
        with tempfile.TemporaryDirectory(prefix="ecco-tests-") as directory:
            paths = input_paths(Path(directory), len(tests))
            for path, test in zip(paths, tests):
                path.write_text(test.input, encoding="utf-8")
            slow, slow_digests = measure_cell(
                "tests_slow",
                self.support,
                payload,
                paths,
                self.settings.test_timeout_s,
                self.settings.memory_limit_bytes,
            )
            fast_run = measure_script(
                "tests_fast",
                fast,
                paths,
                self.settings.test_timeout_s,
                self.settings.memory_limit_bytes,
            )
        slow_passed = sum(1 for own, right in zip(slow_digests, expected) if own == right)
        fast_passed = sum(1 for own, right in zip(fast_run.digests, expected) if own == right)
        result.tests = {
            "slow": f"{slow_passed}/{len(tests)}",
            "fast": f"{fast_passed}/{len(tests)}",
        }
        if fast_passed < len(tests):
            result.detail = fast_run.measurement.error
            return TESTS_FAST
        if slow_passed < len(tests):
            result.detail = slow.error
            return TESTS_SLOW
        return None

    def _probe(self, payload: str, result: PairCalibration) -> tuple[int, float] | None:
        """The largest step whose seed-0 input the slow program runs in the window."""
        chosen = None
        for step in range(
            self.generator.steps - 1,
            -1,
            -1,
        ):
            measurement, _ = measure_cell(
                "probe",
                self.support,
                payload,
                self.inputs(step, 1),
                self.settings.max_seconds,
                self.settings.memory_limit_bytes,
            )
            result.probes.append(
                Probe(
                    step=step,
                    status=measurement.status,
                    seconds=measurement.time_s,
                )
            )
            if not measurement.ok or measurement.time_s > self.settings.max_seconds:
                break
            chosen = (step, measurement.time_s)
            # The next step costs about twice as much; past half the window
            # it would leave it, and finding that out costs a full timeout.
            if 2 * measurement.time_s > self.settings.max_seconds:
                break
        return chosen

    def calibrate(
        self,
        pair: Pair,
        tests: list[ProblemTest],
        pin: Pin | None = None,
    ) -> PairCalibration:
        settings = self.settings
        result = PairCalibration(
            row=pair.row,
            problem=pair.problem,
            generator=self.generator.digest,
            settings=settings.digest,
            node=socket.gethostname(),
            measured_at=_now(),
        )
        try:
            payload = payload_source(pair.slow)
        except WrapError as error:
            return result.exclude(WRAP_FAILED, str(error))

        if tests:
            reason = self._tests(
                payload,
                pair.fast,
                tests,
                result,
            )
            if reason is not None:
                return result.exclude(reason, result.detail)

        if pin is not None:
            result.pinned = pin
            return self._pinned(
                pair,
                payload,
                pin,
                result,
            )

        chosen = self._probe(payload, result)
        if chosen is None:
            first = result.probes[0]
            if first.status == STATUS_TIMEOUT or (first.seconds or 0.0) > settings.max_seconds:
                return result.exclude(TOO_SLOW, f"step {first.step}: {first.status}")
            return result.exclude(SLOW_FAILED, f"step {first.step}: {first.status}")
        step, seconds = chosen
        probe_seconds = {probe.step: probe.seconds for probe in result.probes if probe.seconds}

        count = settings.count_for(seconds)
        slow = None
        slow_digests: list[str] = []
        for _round in range(CORRECTION_ROUNDS):
            if count > settings.max_count:
                reason = TOO_FAST if step == 0 else WINDOW_MISSED
                return result.exclude(
                    reason,
                    f"step {step}: {seconds:.4f} s per input needs {count} inputs, "
                    f"more than {settings.max_count}",
                )
            inputs = self.inputs(step, count)
            slow, slow_digests = measure_cell(
                "slow",
                self.support,
                payload,
                inputs,
                settings.run_timeout_s,
                settings.memory_limit_bytes,
            )
            if not slow.ok:
                return result.exclude(
                    SLOW_FAILED,
                    f"step {step}, {count} inputs: {slow.status} {slow.error}",
                )
            if settings.min_seconds <= slow.time_s <= settings.max_seconds:
                break
            seconds = slow.time_s / count
            if slow.time_s > settings.max_seconds and count == 1:
                # Seed 0 was kinder than the rest: one step smaller.
                if step + 1 >= self.generator.steps:
                    return result.exclude(TOO_SLOW, f"step {step}: {slow.time_s:.1f} s")
                step += 1
                seconds = probe_seconds.get(step, seconds / 2)
                count = settings.count_for(seconds)
                continue
            corrected = settings.count_for(seconds)
            if corrected == count:
                corrected = count + 1 if slow.time_s < settings.min_seconds else count - 1
            count = max(1, corrected)
        else:
            return result.exclude(
                WINDOW_MISSED,
                f"step {step}, {count} inputs: {slow.time_s:.1f} s after "
                f"{CORRECTION_ROUNDS} rounds",
            )
        return self._finish(
            pair,
            step,
            count,
            inputs,
            slow,
            slow_digests,
            result,
        )

    def _pinned(
        self,
        pair: Pair,
        payload: str,
        pin: Pin,
        result: PairCalibration,
    ) -> PairCalibration:
        """The pin's step and count, held to the same window as a probed pair."""
        settings = self.settings
        if not 0 <= pin.step < self.generator.steps or not 1 <= pin.count <= settings.max_count:
            return result.exclude(
                WINDOW_MISSED,
                f"pin out of range: step {pin.step} of {self.generator.steps}, "
                f"count {pin.count} of at most {settings.max_count}",
            )
        inputs = self.inputs(pin.step, pin.count)
        slow, slow_digests = measure_cell(
            "slow",
            self.support,
            payload,
            inputs,
            settings.run_timeout_s,
            settings.memory_limit_bytes,
        )
        if not slow.ok:
            return result.exclude(
                SLOW_FAILED,
                f"pinned step {pin.step}, {pin.count} inputs: {slow.status} {slow.error}",
            )
        if not settings.min_seconds <= slow.time_s <= settings.max_seconds:
            return result.exclude(
                WINDOW_MISSED,
                f"pinned step {pin.step}, {pin.count} inputs: {slow.time_s:.1f} s",
            )
        return self._finish(
            pair,
            pin.step,
            pin.count,
            inputs,
            slow,
            slow_digests,
            result,
        )

    def _finish(
        self,
        pair: Pair,
        step: int,
        count: int,
        inputs: list[Path],
        slow: Measurement,
        slow_digests: list[str],
        result: PairCalibration,
    ) -> PairCalibration:
        """The fast program over the slow one's inputs, and the pair's record."""
        settings = self.settings
        fast = measure_script(
            "fast",
            pair.fast,
            inputs,
            settings.run_timeout_s,
            settings.memory_limit_bytes,
        )
        if not fast.measurement.ok:
            return result.exclude(
                FAST_FAILED,
                f"step {step}, {count} inputs: {fast.measurement.status} {fast.measurement.error}",
            )
        if slow_digests != fast.digests:
            differing = [
                index for index, (own, right) in enumerate(zip(slow_digests, fast.digests))
                if own != right
            ]
            return result.exclude(DISAGREE, f"step {step}: inputs {differing} differ")

        result.step = step
        result.count = count
        result.slow_seconds = slow.time_s
        result.slow_peak_memory_bytes = slow.peak_memory_bytes
        result.fast_seconds = fast.measurement.time_s
        result.fast_peak_memory_bytes = fast.measurement.peak_memory_bytes
        result.input_checksum = inputs_checksum(read_inputs(inputs))
        result.expected = fast.digests
        return result


def validate_problem(
    calibrator: Calibrator,
    results: list[PairCalibration],
    fast_programs: dict[int, str],
    submissions: list[Path],
    settings: ValidationSettings,
) -> list[StepCheck]:
    """Judge every step in use by accepted submissions; exclude what fails.

    The first included pair's fast program answers ``max(count,
    minimum_inputs)`` inputs of the step; every other pair's fast program has
    to agree with it on its own inputs, and a sample of submissions has to
    agree with it on the inputs it finished. *results* are updated in place.
    """
    checks = []
    steps = sorted({result.step for result in results if result.included})
    for step in steps:
        group = [result for result in results if result.included and result.step == step]
        count = max(settings.minimum_inputs, max(result.count for result in group))
        inputs = calibrator.inputs(step, count)
        check = StepCheck(step=step, inputs=count)
        reference = measure_script(
            "reference",
            fast_programs[group[0].row],
            inputs,
            calibrator.settings.run_timeout_s * count / max(group[0].count, 1),
            calibrator.settings.memory_limit_bytes,
        )
        if not reference.measurement.ok:
            check.passed = False
            check.detail = f"reference fast program: {reference.measurement.status}"
            for result in group:
                result.exclude(GENERATOR_SUSPECT, check.detail)
            checks.append(check)
            continue
        expected = reference.digests
        check.distinct_answers = len(set(expected))
        for result in group:
            if result.expected != expected[: result.count]:
                result.exclude(
                    FAST_DIFFERS,
                    f"step {step}: its fast program disagrees with row {group[0].row}'s",
                )

        sample = sorted(submissions)
        sample = random.Random(settings.sample_seed).sample(
            sample,
            min(settings.sample_submissions, len(sample)),
        )
        population = measure_population(
            calibrator.generator.problem,
            step,
            sample,
            inputs,
            calibrator.settings.run_timeout_s,
            settings.parallel,
            calibrator.settings.memory_limit_bytes,
        )
        finished = [entry for entry in population.entries if entry.digests]
        check.sampled = len(sample)
        check.finished = len(finished)
        check.agreeing = sum(
            1 for entry in finished if entry.digests == expected[: len(entry.digests)]
        )
        if check.finished >= settings.minimum_finished:
            check.passed = check.agreeing >= settings.agreement * check.finished
        if check.passed is False:
            check.detail = (
                f"{check.agreeing}/{check.finished} accepted submissions agree "
                "with the fast program"
            )
            for result in group:
                if result.included:
                    result.exclude(GENERATOR_SUSPECT, f"step {step}: {check.detail}")
        checks.append(check)
    return checks
