"""A stochastic cell is held to how much it disagrees with itself.

The original is replayed several times; each result statistic of a variant may
drift by ``k`` times the spread those runs showed, on top of a relative floor.
"""
from unittest.mock import Mock

import pytest

from jumper_extension.adapters.ai_reviewer.benchmark import fingerprint as fp
from jumper_extension.adapters.ai_reviewer.benchmark.models import OK, RunOutcome
from jumper_extension.adapters.ai_reviewer.benchmark.orchestrator import (
    BASELINE_LABEL,
    BenchmarkOrchestrator,
)


def _scalar(value: float) -> dict:
    return {"kind": "scalar", "value": value}


def _array(mean: float, std: float = 1.0, dtype: str = "float64", shape=(4,)) -> dict:
    return {
        "kind": "array",
        "shape": list(shape),
        "dtype": dtype,
        "mean": mean,
        "std": std,
        "min": 0.0,
        "max": 2.0,
    }


# --- fingerprints of numbers in lists and of torch modules ------------------


def test_a_list_of_numbers_is_summarised_like_an_array():
    print_ = fp.fingerprint([1.0, 2, 3.0])

    assert print_["kind"] == "array"
    assert print_["shape"] == [3]
    assert print_["mean"] == pytest.approx(2.0)
    assert print_["min"] == 1.0
    assert print_["max"] == 3.0


def test_a_list_of_bools_is_not_a_list_of_numbers():
    assert fp.fingerprint([True, False]) is None


def test_a_torch_module_is_summarised_by_its_weights():
    torch = pytest.importorskip("torch")
    torch.manual_seed(0)
    model = torch.nn.Linear(3, 2)

    print_ = fp.fingerprint(model)

    weights = torch.cat([parameter.detach().reshape(-1) for parameter in model.parameters()])
    assert print_["kind"] == "array"
    assert print_["shape"] == [weights.numel()]
    assert print_["dtype"] == "torch.float32"
    assert print_["mean"] == pytest.approx(float(weights.double().mean()))
    assert print_["max"] == pytest.approx(float(weights.max()))


def test_a_retrained_module_reads_as_different():
    torch = pytest.importorskip("torch")
    torch.manual_seed(0)
    model = torch.nn.Linear(3, 2)
    before = fp.fingerprint(model)
    with torch.no_grad():
        model.weight.add_(0.5)

    assert fp.compare(before, fp.fingerprint(model)) == fp.DIFFERS


# --- folding several runs into one reference --------------------------------


def test_reference_is_the_mean_and_spread_of_the_runs():
    runs = [{"x": _scalar(1.0)}, {"x": _scalar(1.2)}, {"x": _scalar(0.8)}]

    center, spread, unstable = fp.reference_from(runs)

    assert center["x"]["value"] == pytest.approx(1.0)
    assert spread["x"]["value"] == pytest.approx(0.4)
    assert unstable == []


def test_array_statistics_are_folded_one_by_one():
    runs = [{"a": _array(1.0, std=2.0)}, {"a": _array(3.0, std=2.0)}]

    center, spread, _ = fp.reference_from(runs)

    assert center["a"]["mean"] == pytest.approx(2.0)
    assert spread["a"]["mean"] == pytest.approx(2.0)
    assert spread["a"]["std"] == 0.0


def test_a_result_whose_shape_changes_between_runs_is_unstable():
    runs = [{"a": _array(1.0, shape=(4,))}, {"a": _array(1.0, shape=(5,))}]

    center, _, unstable = fp.reference_from(runs)

    assert "a" not in center
    assert unstable == ["a"]


def test_a_single_run_is_its_own_reference():
    run = {"x": _scalar(2.0)}

    assert fp.reference_from([run]) == (run, {}, [])


def test_texts_that_agree_are_kept_and_ones_that_do_not_are_unstable():
    same = fp.fingerprint(["a\n"])
    runs = [
        {"t": same, "u": fp.fingerprint(["x"])},
        {"t": same, "u": fp.fingerprint(["y"])},
    ]

    center, _, unstable = fp.reference_from(runs)

    assert center["t"] == same
    assert unstable == ["u"]


# --- comparing within the band -------------------------------------------


def test_a_drift_inside_k_times_the_spread_matches():
    center, spread, _ = fp.reference_from([{"x": _scalar(1.0)}, {"x": _scalar(1.1)}])

    assert fp.compare_all(center, {"x": _scalar(1.2)}, spread=spread, k=2.0)[0] == fp.MATCH


def test_a_drift_beyond_k_times_the_spread_differs():
    center, spread, _ = fp.reference_from([{"x": _scalar(1.0)}, {"x": _scalar(1.1)}])

    verdict, differing, _ = fp.compare_all(center, {"x": _scalar(1.5)}, spread=spread, k=2.0)

    assert verdict == fp.DIFFERS
    assert differing == ["x"]


def test_without_a_band_the_relative_floor_alone_decides():
    assert fp.compare_all({"x": _scalar(1.0)}, {"x": _scalar(1.0 + 1e-7)})[0] == fp.MATCH
    assert fp.compare_all({"x": _scalar(1.0)}, {"x": _scalar(1.01)})[0] == fp.DIFFERS


def test_single_precision_gets_the_wider_floor():
    baseline = {"a": _array(1.0, dtype="torch.float32")}
    variant = {"a": _array(1.0005, dtype="torch.float32")}

    assert fp.compare_all(baseline, variant)[0] == fp.DIFFERS
    assert fp.compare_all(baseline, variant, low_precision_rel_tol=1e-3)[0] == fp.MATCH


def test_double_precision_keeps_the_narrow_floor():
    baseline = {"a": _array(1.0)}
    variant = {"a": _array(1.0005)}

    assert fp.compare_all(baseline, variant, low_precision_rel_tol=1e-3)[0] == fp.DIFFERS


# --- the orchestrator -----------------------------------------------------


def _noisy_runner(baseline_values: list[float], variant_values: dict[str, list[float]]):
    """A runner whose each replay binds the next value of a scripted sequence."""
    runner = Mock()
    sequences = {"base": iter(baseline_values)}
    sequences.update({code: iter(values) for code, values in variant_values.items()})
    calls = []

    def run_once(code, tag, timeout=None):
        calls.append(code)
        return RunOutcome(
            status=OK,
            duration_s=4.0 if code == "base" else 1.0,
            wall_s=5.0,
            fingerprints={"x": _scalar(next(sequences[code]))},
        )

    runner.run_once = run_once
    runner.cross_check_baseline = lambda code, tag="cross_check": None
    runner.calls = calls
    return runner


def _orchestrator(runner, **kwargs) -> BenchmarkOrchestrator:
    return BenchmarkOrchestrator(
        runner=runner,
        fix_fn=lambda code, error, label: None,
        runs=kwargs.pop("runs", 3),
        baseline_runs=kwargs.pop("baseline_runs", 5),
        fix_attempts=1,
        **kwargs,
    )


_BASELINE = [1.00, 1.02, 0.98, 1.01, 0.99]  # spread 0.04, band +-0.08 at k=2


def test_the_original_is_replayed_more_often_than_a_variant():
    runner = _noisy_runner(_BASELINE, {"fast": [1.0, 1.0, 1.0]})

    _orchestrator(runner).run("base", [("1", "fast")])

    assert runner.calls.count("base") == 5
    assert runner.calls.count("fast") == 3


def test_the_original_is_never_replayed_less_than_a_variant():
    runner = _noisy_runner([1.0] * 4, {"fast": [1.0] * 4})

    _orchestrator(runner, runs=4, baseline_runs=2).run("base", [("1", "fast")])

    assert runner.calls.count("base") == 4


def test_a_variant_inside_the_noise_of_the_original_is_correct():
    runner = _noisy_runner(_BASELINE, {"fast": [1.05, 0.95, 1.07]})

    results = _orchestrator(runner).run("base", [("1", "fast")])

    assert results["1"].correctness == fp.MATCH


def test_a_variant_outside_the_noise_of_the_original_differs():
    runner = _noisy_runner(_BASELINE, {"wrong": [1.5, 1.5, 1.5]})

    results = _orchestrator(runner).run("base", [("1", "wrong")])

    assert results["1"].correctness == fp.DIFFERS
    assert results["1"].differing_names == ["x"]


def test_every_run_of_a_variant_has_to_land_in_the_band():
    # The last run is fine; an earlier one is not.
    runner = _noisy_runner(_BASELINE, {"wobbly": [1.0, 1.5, 1.0]})

    results = _orchestrator(runner).run("base", [("1", "wobbly")])

    assert results["1"].correctness == fp.DIFFERS


def test_the_baseline_records_its_reference_and_spread():
    runner = _noisy_runner(_BASELINE, {"fast": [1.0, 1.0, 1.0]})

    results = _orchestrator(runner).run("base", [("1", "fast")])

    baseline = results[BASELINE_LABEL]
    assert baseline.fingerprints["x"]["value"] == pytest.approx(1.0)
    assert baseline.noise_spread["x"]["value"] == pytest.approx(0.04)
    assert len(baseline.run_fingerprints) == 5
    assert len(results["1"].run_fingerprints) == 3


def test_with_k_zero_only_the_relative_floor_is_left():
    runner = _noisy_runner(_BASELINE, {"fast": [1.05, 1.05, 1.05]})

    results = _orchestrator(runner, noise_k=0.0).run("base", [("1", "fast")])

    assert results["1"].correctness == fp.DIFFERS
