"""What one real replay leaves behind once the runner has read it back."""

from __future__ import annotations

from jumper_extension.adapters.ai_reviewer.benchmark.runner import BenchmarkRunner

# Long enough for a 50 ms sampler to catch it several times.
_SAMPLED_CELL = "import time\ntime.sleep(0.5)\ny = 1"


def _run_once(tmp_path, keep_perf_series: bool):
    runner = BenchmarkRunner(
        prefix_cells=[],
        interval=0.05,
        work_dir=str(tmp_path),
        keep_perf_series=keep_perf_series,
    )
    try:
        return runner.run_once(_SAMPLED_CELL, tag="variant_0")
    finally:
        runner.close()


def test_perf_samples_of_the_timed_cell_are_kept_when_asked(tmp_path):
    outcome = _run_once(tmp_path, keep_perf_series=True)

    assert outcome.ok, outcome.error
    series = outcome.perf_series
    assert series["time"]
    # Column-aligned, like the raw_perf the live review sends the model.
    assert {len(values) for values in series.values()} == {len(series["time"])}
    assert set(outcome.metrics) <= set(series)


def test_perf_samples_are_dropped_by_default(tmp_path):
    outcome = _run_once(tmp_path, keep_perf_series=False)

    assert outcome.ok, outcome.error
    assert outcome.metrics
    assert outcome.perf_series == {}


# A pool started at the top level of the cell under test. Run as an import, the
# workers waited forever on the module's import lock to find `_square`.
_POOL_CELL = """\
import multiprocessing

def _square(value):
    return value * value

with multiprocessing.get_context("fork").Pool(2) as pool:
    squares = pool.map(_square, range(8))
"""

# A program that does its work only when run as a script, as Jupyter runs cells.
_GUARDED_CELL = """\
import time

def main():
    time.sleep(0.5)

if __name__ == "__main__":
    main()
"""


def _replay(tmp_path, cell: str):
    runner = BenchmarkRunner(
        prefix_cells=[],
        interval=0.05,
        work_dir=str(tmp_path),
    )
    try:
        return runner.run_once(cell, tag="variant_0", timeout=60)
    finally:
        runner.close()


def test_a_process_pool_in_the_cell_under_test_finishes(tmp_path):
    outcome = _replay(tmp_path, _POOL_CELL)

    assert outcome.ok, outcome.error


def test_the_cell_under_test_runs_as_main(tmp_path):
    outcome = _replay(tmp_path, _GUARDED_CELL)

    assert outcome.ok, outcome.error
    assert outcome.duration_s >= 0.5
