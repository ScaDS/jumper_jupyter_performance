"""Seeded replays repeat themselves; unseeded ones are left to entropy."""
import random

import pytest

from jumper_extension.adapters.ai_reviewer.benchmark import seeding
from jumper_extension.adapters.ai_reviewer.benchmark.replay.base import ReplayContext
from jumper_extension.adapters.ai_reviewer.benchmark.replay.full import FullReplayStrategy
from jumper_extension.adapters.ai_reviewer.benchmark.runner import BenchmarkRunner
from jumper_extension.adapters.ai_reviewer.language import get_adapter


def test_apply_seeds_random_and_numpy_the_same_way_twice():
    numpy = pytest.importorskip("numpy")

    seeding.apply(7)
    first = (random.random(), float(numpy.random.rand()))
    seeding.apply(7)
    second = (random.random(), float(numpy.random.rand()))

    assert first == second


def test_apply_reads_the_seed_from_the_environment(monkeypatch):
    monkeypatch.setenv(seeding.SEED_ENV, "3")

    assert "random" in seeding.apply()


def test_apply_without_a_seed_does_nothing(monkeypatch):
    monkeypatch.delenv(seeding.SEED_ENV, raising=False)

    assert seeding.apply() == []


def test_torch_is_seeded_once_something_imported_it():
    torch = pytest.importorskip("torch")

    seeding.apply(5)
    first = torch.rand(3)
    seeding.apply(5)

    assert torch.equal(first, torch.rand(3))


def _context(tmp_path, seed):
    return ReplayContext(
        prefix_cells=[],
        interval=0.05,
        work_dir=str(tmp_path),
        adapter=get_adapter("python"),
        seed=seed,
    )


def test_a_replay_is_handed_the_seed(tmp_path):
    env = FullReplayStrategy(_context(tmp_path, 11)).child_env()

    assert env[seeding.SEED_ENV] == "11"


def test_an_inherited_seed_does_not_leak_into_an_unseeded_replay(tmp_path, monkeypatch):
    monkeypatch.setenv(seeding.SEED_ENV, "99")

    env = FullReplayStrategy(_context(tmp_path, None)).child_env()

    assert seeding.SEED_ENV not in env


_PREFIX = [{"index": 0, "raw_cell": "import numpy as np\ndata = np.random.rand(100)", "cell_magics": []}]
_CELL = "total = float(data.sum() + np.random.rand(100).sum())"


def _total(tmp_path, seed, tag):
    pytest.importorskip("numpy")
    runner = BenchmarkRunner(
        prefix_cells=_PREFIX,
        interval=0.05,
        work_dir=str(tmp_path),
        seed=seed,
    )
    try:
        outcome = runner.run_once(_CELL, tag=tag)
    finally:
        runner.close()
    assert outcome.ok, outcome.error
    return outcome.fingerprints["total"]["value"]


def test_two_seeded_full_replays_bind_the_same_result(tmp_path):
    assert _total(tmp_path, 0, "a") == _total(tmp_path, 0, "b")


def test_two_unseeded_full_replays_draw_from_entropy(tmp_path):
    assert _total(tmp_path, None, "a") != _total(tmp_path, None, "b")


def _options(line: str) -> dict:
    from jumper_extension.core.parsers import build_ai_review_parser
    from jumper_extension.core.service import _benchmark_options

    return _benchmark_options(build_ai_review_parser().parse_args(line.split()))


def test_the_magic_passes_the_seed_and_the_baseline_runs():
    options = _options("--benchmark --seed 3 --baseline-runs 6")

    assert options["seed"] == 3
    assert options["baseline_runs"] == 6


def test_no_seed_turns_seeding_off_explicitly():
    assert _options("--benchmark --no-seed") == {"seed": None}


def test_leaving_both_off_defers_to_the_config():
    assert "seed" not in _options("--benchmark")
