"""cli.verify for the ECCO usecases cli.build_ecco generated.

Same protocol as the hand-written ones - a fresh process per program, the
pair's fast solution as the source of expected answers, the CodeNet
submissions as the Runtime % / Memory % spectrum - with two differences that
make 794 pairs affordable:

- the inputs are files, written once per run for each problem and step
  (``verification/inputs/``), so nothing measured includes generating them;
- the spectrum is measured once per problem and step
  (``verification/populations/``) over as many inputs as the most demanding
  usecase of the run needs, and each usecase reads its share from it.

and one addition: a program is correct when it agrees with the fast one on
the scaled inputs **and** prints the expected output on ECCO's own tests,
public and private. The scaled inputs have no published answers, and a
usecase that runs one of them would otherwise take a constant "Yes" for a
correct rewrite half of the time.
"""

from __future__ import annotations

import logging
from pathlib import Path

from jumper_ablations.usecases.registry import Usecase
from jumper_ablations.verification.measure import notebook_parts
from jumper_ablations.verification.population import (
    Population,
    measure_population,
    population_path,
    spectrum_for,
)
from jumper_ablations.verification.scaled_inputs import (
    answer_digest,
    check_inputs,
    full_prefix,
    measure_cell,
    measure_script,
    support_prefix,
    write_inputs,
)
from jumper_ablations.verification.schema import (
    HUMAN_FAST,
    ORIGINAL,
    VERIFICATION_DIRECTORY,
    Measurement,
    References,
    write_model,
)

logger = logging.getLogger("jumper_ablations")

INPUTS_DIRECTORY = "inputs"
# Generating a step's inputs is the prefix's work, not a measurement; this
# only stops a broken generator from hanging the job.
GENERATION_TIMEOUT_S = 1800.0


def is_generated(usecase: Usecase) -> bool:
    spec = usecase.manifest.verification
    return spec is not None and spec.kind == "ecco" and spec.inputs_step is not None


def _problem(usecase: Usecase) -> str:
    return str(usecase.manifest.dataset["problem"])


def _key(usecase: Usecase) -> tuple[str, int]:
    return _problem(usecase), usecase.manifest.verification.inputs_step


class GeneratedEcco:
    """Inputs and populations of one run, shared by its generated usecases."""

    def __init__(
        self,
        run_path: Path,
        usecases: list[Usecase],
        with_population: bool = True,
    ):
        self.root = Path(run_path) / VERIFICATION_DIRECTORY
        # Off, the CodeNet spectrum is not measured: references and every
        # suggestion still are, so correctness and memory are complete.
        self.with_population = with_population
        self.needed: dict[tuple[str, int], int] = {}
        # Per usecase id: checked once, read for every suggestion of it.
        self._checked_inputs: dict[str, list[Path]] = {}
        self._supports: dict[str, str] = {}
        self._tests: dict[Path, tuple[list[Path], list[str]]] = {}
        for usecase in usecases:
            if is_generated(usecase):
                key = _key(usecase)
                count = usecase.manifest.verification.inputs_count
                self.needed[key] = max(self.needed.get(key, 0), count)

    def _inputs(self, usecase: Usecase) -> list[Path]:
        """All the step's input files this run needs, checked for this usecase."""
        if usecase.id in self._checked_inputs:
            return self._checked_inputs[usecase.id]
        problem, step = _key(usecase)
        spec = usecase.manifest.verification
        paths = write_inputs(
            full_prefix(usecase),
            step,
            self.needed[(problem, step)],
            self.root / INPUTS_DIRECTORY / problem / f"step_{step}",
            GENERATION_TIMEOUT_S,
        )
        check_inputs(paths[: spec.inputs_count], spec.calibration["input_checksum"])
        self._checked_inputs[usecase.id] = paths
        return paths

    def _problem_tests(self, usecase: Usecase) -> tuple[list[Path], list[str]]:
        """ECCO's tests of the usecase's problem, and their expected answers."""
        spec = usecase.manifest.verification
        if not spec.tests:
            return [], []
        directory = usecase.manifest_path.parent / spec.tests
        if directory not in self._tests:
            inputs = sorted(directory.glob("input_*.txt"))
            expected = [
                answer_digest(
                    path.with_name(path.name.replace("input_", "output_")).read_text(
                        encoding="utf-8"
                    )
                )
                for path in inputs
            ]
            self._tests[directory] = (inputs, expected)
        return self._tests[directory]

    def _passes_tests(self, usecase: Usecase, code: str) -> tuple[bool, str]:
        inputs, expected = self._problem_tests(usecase)
        if not inputs:
            return True, ""
        measurement, digests = measure_cell(
            "tests",
            self._support(usecase),
            code,
            inputs,
            usecase.manifest.verification.timeout_s,
        )
        if not measurement.ok:
            return False, f"ECCO's tests: {measurement.status} {measurement.error}"
        failed = sum(1 for own, right in zip(digests, expected) if own != right)
        if failed:
            return False, f"ECCO's tests: {failed}/{len(expected)} wrong"
        return True, ""

    def _correct(
        self,
        usecase: Usecase,
        code: str,
        measurement: Measurement,
        digests: list[str],
        expected: list[str],
    ) -> None:
        """Agreement on the scaled inputs, then ECCO's tests; sets ``correct``."""
        if not measurement.ok:
            return
        measurement.correct = bool(expected) and digests == expected
        if measurement.correct:
            measurement.correct, note = self._passes_tests(usecase, code)
            if note:
                measurement.error = note

    def _support(self, usecase: Usecase) -> str:
        if usecase.id not in self._supports:
            self._supports[usecase.id] = support_prefix(usecase)
        return self._supports[usecase.id]

    def _population(self, usecase: Usecase, inputs: list[Path]) -> Population:
        problem, step = _key(usecase)
        path = population_path(
            self.root,
            problem,
            step,
        )
        if path.is_file():
            population = Population.model_validate_json(path.read_text(encoding="utf-8"))
            if population.inputs >= len(inputs):
                return population
        spec = usecase.manifest.verification
        submissions = sorted((usecase.manifest_path.parent / spec.submissions).glob("*.py"))
        logger.info(
            f"{problem} step {step}: measuring {len(submissions)} submissions "
            f"over {len(inputs)} inputs"
        )
        population = measure_population(
            problem,
            step,
            submissions,
            inputs,
            spec.timeout_s,
            spec.parallel_submissions,
        )
        write_model(population, path)
        return population

    def references(self, usecase: Usecase) -> References:
        spec = usecase.manifest.verification
        count = spec.inputs_count
        inputs = self._inputs(usecase)
        own = inputs[:count]
        support = self._support(usecase)
        _prefix, payload = notebook_parts(usecase)

        references = References(usecase=usecase.id, kind="ecco")
        original, original_digests = measure_cell(
            ORIGINAL,
            support,
            payload,
            own,
            spec.timeout_s,
        )
        fast_code = (usecase.manifest_path.parent / spec.reference_solution).read_text(
            encoding="utf-8"
        )
        fast = measure_script(
            HUMAN_FAST,
            fast_code,
            own,
            spec.timeout_s,
        )
        expected = fast.digests if fast.measurement.ok else []
        # The slow and the fast solution have to agree, or the generator wrote
        # inputs outside the problem's constraints; the build checked this
        # once, and a run on another node checks it again.
        self._correct(
            usecase,
            payload,
            original,
            original_digests,
            expected,
        )
        if fast.measurement.ok:
            fast.measurement.correct = True
        references.entries[ORIGINAL] = original
        references.entries[HUMAN_FAST] = fast.measurement
        references.expected_answers = [[digest] for digest in expected]
        if expected and self.with_population:
            references.population = self.spectrum(usecase, expected)
        return references

    def spectrum(self, usecase: Usecase, expected: list[str]) -> list[Measurement]:
        """The CodeNet spectrum as *usecase* sees it, measured if need be."""
        return spectrum_for(
            self._population(usecase, self._inputs(usecase)),
            usecase.manifest.verification.inputs_count,
            expected,
        )

    def suggestion(
        self,
        usecase: Usecase,
        label: str,
        code: str,
        references: References,
    ) -> Measurement:
        spec = usecase.manifest.verification
        own = self._inputs(usecase)[: spec.inputs_count]
        measurement, digests = measure_cell(
            label,
            self._support(usecase),
            code,
            own,
            spec.timeout_s,
        )
        self._correct(
            usecase,
            code,
            measurement,
            digests,
            [answer[0] for answer in references.expected_answers],
        )
        return measurement
