"""Turn ECCO's edit/test pairs into usecases.

    python -m jumper_ablations.cli.build_ecco stage=download
    python -m jumper_ablations.cli.build_ecco                     # calibrate
    python -m jumper_ablations.cli.build_ecco stage=assemble

``calibrate`` is resumable and shardable: a pair whose result is on disk,
built with the same generator and the same settings, is not measured again,
and ``shard.index``/``shard.count`` give an array task every count-th
problem. It times programs, so it belongs on the nodes the sweep runs on.
See ``jumper_ablations/ecco`` for what each stage does and
``configs/ecco_build.yaml`` for the knobs.
"""

from __future__ import annotations

import dataclasses
import logging
import sys
from pathlib import Path

import hydra
from omegaconf import DictConfig

from jumper_ablations.cli.common import configure_logging
from jumper_ablations.ecco import dataset
from jumper_ablations.ecco.assemble import assemble
from jumper_ablations.ecco.calibrate import (
    EXCLUDED,
    NO_GENERATOR,
    CalibrationSettings,
    Calibrator,
    PairCalibration,
    Pin,
    ProblemReport,
    Rename,
    ValidationSettings,
    validate_problem,
)
from jumper_ablations.ecco.generators import Generator, load_generator
from jumper_ablations.ecco.wrap import rename_bound_names
from jumper_ablations.files import write_atomically
from jumper_ablations.paths import CLI_CONFIG_PATH, register_resolvers

logger = logging.getLogger("jumper_ablations")

STALE = "stale_calibration"

register_resolvers()


def _calibration_settings(config: DictConfig) -> CalibrationSettings:
    section = config.calibration
    return CalibrationSettings(
        min_seconds=float(section.min_seconds),
        max_seconds=float(section.max_seconds),
        aim_seconds=float(section.aim_seconds),
        max_count=int(section.max_count),
        timeout_factor=float(section.timeout_factor),
        memory_limit_bytes=int(float(section.memory_limit_gb) * 2**30),
        test_timeout_s=float(section.test_timeout_s),
        test_kinds=tuple(str(kind) for kind in section.test_kinds),
    )


def _pins(config: DictConfig) -> dict[int, Pin]:
    """The hand-chosen steps and counts of ``pinned``, by row."""
    return {
        int(entry.row): Pin(
            step=int(entry.step),
            count=int(entry.count),
            why=str(entry.why),
        )
        for entry in config.pinned or []
    }


def _renames(config: DictConfig) -> dict[int, Rename]:
    """The hand-renamed names of ``renamed``, by row."""
    return {
        int(entry.row): Rename(
            names={str(old): str(new) for old, new in entry.names.items()},
            why=str(entry.why),
        )
        for entry in config.renamed or []
    }


def _validation_settings(config: DictConfig) -> ValidationSettings:
    section = config.validation
    return ValidationSettings(
        sample_submissions=int(section.sample_submissions),
        sample_seed=int(section.sample_seed),
        agreement=float(section.agreement),
        minimum_finished=int(section.minimum_finished),
        minimum_inputs=int(section.minimum_inputs),
        parallel=int(section.parallel),
    )


def _selected_pairs(config: DictConfig, dataset_directory: Path) -> list[dataset.Pair]:
    pairs = dataset.load_pairs(dataset_directory)
    if config.problems is not None:
        wanted = set(config.problems)
        pairs = [pair for pair in pairs if pair.problem in wanted]
    if config.rows is not None:
        wanted_rows = {int(row) for row in config.rows}
        pairs = [pair for pair in pairs if pair.row in wanted_rows]
    # Calibration measures, and the notebook carries, the renamed program.
    renames = _renames(config)
    return [
        dataclasses.replace(pair, slow=rename_bound_names(pair.slow, renames[pair.row].names))
        if pair.row in renames
        else pair
        for pair in pairs
    ]


def _by_problem(pairs: list[dataset.Pair]) -> dict[str, list[dataset.Pair]]:
    grouped: dict[str, list[dataset.Pair]] = {}
    for pair in pairs:
        grouped.setdefault(pair.problem, []).append(pair)
    return dict(sorted(grouped.items()))


def _pair_path(problem_directory: Path, row: int) -> Path:
    return problem_directory / "pairs" / f"row_{row}.json"


def _load_result(path: Path) -> PairCalibration | None:
    if not path.is_file():
        return None
    return PairCalibration.model_validate_json(path.read_text(encoding="utf-8"))


def _write(path: Path, model) -> None:
    write_atomically(path, model.model_dump_json(indent=2))


def _calibrate_problem(
    problem: str,
    pairs: list[dataset.Pair],
    config: DictConfig,
    dataset_directory: Path,
    build_directory: Path,
) -> None:
    problem_directory = build_directory / problem
    generator = load_generator(problem)
    settings = _calibration_settings(config)
    if generator is None:
        for pair in pairs:
            result = PairCalibration(row=pair.row, problem=problem)
            _write(_pair_path(problem_directory, pair.row), result.exclude(NO_GENERATOR))
        _write(
            problem_directory / "problem.json",
            ProblemReport(problem=problem, pairs=len(pairs)),
        )
        logger.info(f"{problem}: no generator, {len(pairs)} pair(s) left out")
        return

    calibrator = Calibrator(
        generator,
        problem_directory,
        settings,
    )
    tests = dataset.problem_tests(
        dataset_directory,
        problem,
        settings.test_kinds,
    )
    pins = _pins(config)
    renames = _renames(config)
    results = []
    for pair in pairs:
        path = _pair_path(problem_directory, pair.row)
        result = _load_result(path)
        pin = pins.get(pair.row)
        rename = renames.get(pair.row)
        fresh = (
            result is not None
            and result.generator == generator.digest
            and result.settings == settings.digest
            and result.pinned == pin
            and result.renamed == rename
        )
        if not fresh:
            result = calibrator.calibrate(
                pair,
                tests,
                pin,
            )
            result.renamed = rename
            _write(path, result)
        logger.info(
            f"{problem} row {pair.row}: {result.status} {result.reason} "
            f"step={result.step} count={result.count} slow={result.slow_seconds}"
        )
        results.append(result)

    submissions_directory = Path(config.usecases_root) / problem / "submissions"
    submissions = sorted(submissions_directory.glob("*.py"))
    if not submissions:
        logger.warning(
            f"{problem}: no submissions in {submissions_directory}; its inputs "
            "go unjudged. Run scripts/fetch_codenet_submissions.py --ecco-edit"
        )
    fast_programs = {pair.row: pair.fast for pair in pairs}
    checks = validate_problem(
        calibrator,
        results,
        fast_programs,
        submissions,
        _validation_settings(config),
    )
    for result in results:
        _write(_pair_path(problem_directory, result.row), result)
    report = ProblemReport(
        problem=problem,
        generator=generator.digest,
        steps=generator.steps,
        pairs=len(pairs),
        included=sum(1 for result in results if result.included),
        submissions=len(submissions),
        step_checks=checks,
    )
    _write(problem_directory / "problem.json", report)
    logger.info(f"{problem}: {report.included}/{report.pairs} included, checks {checks}")


def _calibrate(config: DictConfig) -> int:
    dataset_directory = dataset.revision_directory(Path(config.dataset_root))
    build_directory = dataset.revision_directory(Path(config.build_root))
    problems = _by_problem(_selected_pairs(config, dataset_directory))
    names = list(problems)[int(config.shard.index) :: int(config.shard.count)]
    logger.info(f"shard {config.shard.index}/{config.shard.count}: problems {names}")
    for problem in names:
        _calibrate_problem(
            problem,
            problems[problem],
            config,
            dataset_directory,
            build_directory,
        )
    return 0


def _assemble(config: DictConfig) -> int:
    dataset_directory = dataset.revision_directory(Path(config.dataset_root))
    build_directory = dataset.revision_directory(Path(config.build_root))
    pairs = _selected_pairs(config, dataset_directory)
    results = {}
    generators: dict[str, Generator | None] = {}
    tests: dict[str, list[dataset.ProblemTest]] = {}
    for pair in pairs:
        result = _load_result(_pair_path(build_directory / pair.problem, pair.row))
        if result is None:
            continue
        results[pair.row] = result
        if not result.included:
            continue
        if pair.problem not in generators:
            generators[pair.problem] = load_generator(pair.problem)
            # The tests calibration held the pair to, and the ones a
            # suggestion is held to in turn.
            tests[pair.problem] = dataset.problem_tests(
                dataset_directory,
                pair.problem,
                _calibration_settings(config).test_kinds,
            )
        # A generator changed after the pair was calibrated would write other
        # inputs than the ones its checksum names; the notebook's own assert
        # would catch it, but only once a sweep had started.
        generator = generators[pair.problem]
        if generator is None or generator.digest != result.generator:
            result.exclude(STALE, "the generator changed since; calibrate again")
    included = assemble(
        pairs,
        results,
        generators,
        tests,
        Path(config.usecases_root),
        Path(config.suite_path),
        Path(config.link),
        config.family,
        float(config.verification.timeout_s),
        int(config.verification.parallel_submissions),
    )
    excluded = sum(
        1
        for pair in pairs
        if results.get(pair.row) is None or results[pair.row].status == EXCLUDED
    )
    logger.info(
        f"{len(included)} usecases written to {config.usecases_root}, "
        f"{excluded} pairs left out (pairs.csv says why)"
    )
    return 0


@hydra.main(
    version_base=None,
    config_path=CLI_CONFIG_PATH,
    config_name="ecco_build",
)
def main(config: DictConfig) -> int:
    configure_logging()
    if config.stage == "download":
        directory = dataset.download(Path(config.dataset_root))
        logger.info(f"ECCO {dataset.REVISION} in {directory}")
        return 0
    if config.stage == "calibrate":
        return _calibrate(config)
    if config.stage == "assemble":
        return _assemble(config)
    raise ValueError(f"unknown stage {config.stage!r}: download, calibrate or assemble")


if __name__ == "__main__":
    sys.exit(main())
