"""The Diagrams page reads cli.verify's output and places every program on it.

Like the rest of the monitor, it must answer for a run that has no
verification yet, or half of one; and where it does answer, a point must mean
what the metric of the same name means in summary.csv.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from monitor import diagrams, model

DEFINITION = {
    "schema_version": 1,
    "run_id": "r1",
    "suite": {
        "id": "demo",
        "usecases": ["ecco/pair", "ecco/unverified"],
        "ablations": ["base", "no_timing"],
    },
    "usecases": {"ecco/pair": {"id": "ecco/pair", "title": "A pair"}},
}

MEBIBYTE = 1048576


def _measurement(
    label: str,
    time_s: float | None,
    memory: int | None = 100 * MEBIBYTE,
    status: str = "ok",
    correct: bool | None = True,
) -> dict:
    return {
        "label": label,
        "status": status,
        "time_s": time_s,
        "peak_memory_bytes": memory,
        "correct": correct,
        "error": "",
    }


def _did_not_run(label: str, status: str) -> dict:
    return _measurement(
        label,
        None,
        memory=None,
        status=status,
        correct=None,
    )


def _run(tmp_path: Path, meta: dict = DEFINITION) -> Path:
    run = tmp_path / "r1"
    (run / "records").mkdir(parents=True)
    (run / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return run


def _references(
    run: Path,
    slow: float = 20.0,
    fast: float = 2.0,
    slow_memory: int = 400 * MEBIBYTE,
) -> Path:
    directory = run / "verification" / model.slug("ecco/pair")
    directory.mkdir(parents=True, exist_ok=True)
    body = {
        "usecase": "ecco/pair",
        "kind": "ecco",
        "entries": {
            "original": _measurement(
                "original",
                slow,
                slow_memory,
            ),
            "human_fast": _measurement("human_fast", fast),
        },
        "population": [
            _measurement("s1", 1.0),
            _measurement("s2", 4.0),
            _measurement("s3", 8.0),
            _did_not_run("s4", "timeout"),
            _measurement(
                "s5",
                0.5,
                correct=False,
            ),
            _did_not_run("s6", "failed"),
        ],
        "expected_answers": [],
    }
    (directory / "references.json").write_text(
        json.dumps(body),
        encoding="utf-8",
    )
    return directory


def _review(
    run: Path,
    reviewer_run_id: str,
    suggestions: list[dict],
    ablation: str = "base",
    repetition: int = 0,
):
    directory = run / "verification" / model.slug("ecco/pair")
    body = {
        "usecase": "ecco/pair",
        "ablation": ablation,
        "reviewer_run_id": reviewer_run_id,
        "suggestions": {one["label"]: one for one in suggestions},
    }
    (directory / f"{reviewer_run_id}.json").write_text(
        json.dumps(body),
        encoding="utf-8",
    )
    record_id = (
        f"{model.slug('ecco/pair')}__{ablation}__r{repetition:02d}"
        "__g01__review__none"
    )
    record = {
        "identity": {
            "record_id": record_id,
            "usecase": "ecco/pair",
            "ablation": ablation,
            "repetition": repetition,
            "generation": 1,
            "phase": "review",
            "reviewer_run_id": reviewer_run_id,
        },
        "outputs": {
            "suggestions": [
                {"index": one["label"], "title": f"idea {one['label']}"}
                for one in suggestions
            ],
        },
    }
    (run / "records" / f"{record_id}.json").write_text(
        json.dumps(record),
        encoding="utf-8",
    )


def test_a_run_without_verification_is_described_rather_than_refused(tmp_path):
    run = _run(tmp_path)
    found = diagrams.read_diagrams(run)
    assert [one["verified"] for one in found["usecases"]] == [False, False]
    assert found["suggestions"] == []
    assert found["presets"] == ["base", "no_timing"]


def test_the_two_humans_bound_the_normalised_axis(tmp_path):
    run = _run(tmp_path)
    _references(run)
    found = diagrams.read_diagrams(run)
    pair = found["usecases"][0]
    slow = pair["references"]["slow"]["values"]
    fast = pair["references"]["fast"]["values"]
    assert slow["speedup"] == pytest.approx(1.0)
    assert fast["speedup"] == pytest.approx(10.0)
    assert slow["speedup_share"] == pytest.approx(0.0)
    assert fast["speedup_share"] == pytest.approx(1.0)
    assert fast["memory_reduction"] == pytest.approx(4.0)
    assert found["usecases"][1]["verified"] is False


def test_a_suggestion_takes_its_place_in_the_grid_from_its_record(tmp_path):
    run = _run(tmp_path)
    _references(run)
    _review(
        run,
        "abc12345",
        [_measurement("1", 2.0), _measurement("2", 0.2)],
        ablation="no_timing",
        repetition=2,
    )
    found = diagrams.read_diagrams(run)
    first, second = found["suggestions"]
    position = (first["ablation"], first["repetition"], first["generation"])
    assert position == ("no_timing", 2, 1)
    assert first["title"] == "idea 1"
    assert second["values"]["speedup"] == pytest.approx(100.0)
    # log(20 / 0.2) / log(20 / 2) = 2: twice as far as the human went.
    assert second["values"]["speedup_share"] == pytest.approx(2.0)


def test_the_percentile_ranks_against_the_spectrum_runtime_percentile_uses(
    tmp_path,
):
    # Four on the spectrum: 1, 4 and 8 s, and a timeout counted as slower
    # than anything. The wrong answer and the crash are not on it.
    run = _run(tmp_path)
    _references(run)
    _review(
        run,
        "abc12345",
        [_measurement("1", 3.0)],
    )
    point = diagrams.read_diagrams(run)["suggestions"][0]
    assert point["values"]["runtime_percentile"] == pytest.approx(75.0)


def test_each_suggestion_is_correct_wrong_or_did_not_run(tmp_path):
    run = _run(tmp_path)
    _references(run)
    _review(
        run,
        "abc12345",
        [
            _measurement("1", 3.0),
            _measurement(
                "2",
                3.0,
                correct=False,
            ),
            _did_not_run("3", "failed"),
        ],
    )
    found = diagrams.read_diagrams(run)
    verdicts = [one["verdict"] for one in found["suggestions"]]
    assert verdicts == ["correct", "wrong", "failed"]
    assert found["suggestions"][2]["values"]["speedup"] is None


def test_a_pair_whose_humans_tie_has_no_share_to_measure(tmp_path):
    run = _run(tmp_path)
    _references(
        run,
        slow=2.0,
        fast=2.0,
    )
    _review(
        run,
        "abc12345",
        [_measurement("1", 1.0)],
    )
    found = diagrams.read_diagrams(run)
    fast = found["usecases"][0]["references"]["fast"]
    assert fast["values"]["speedup_share"] is None
    assert found["suggestions"][0]["values"]["speedup_share"] is None


def test_a_half_written_review_is_skipped(tmp_path):
    run = _run(tmp_path)
    directory = _references(run)
    _review(
        run,
        "abc12345",
        [_measurement("1", 3.0)],
    )
    (directory / "def67890.json").write_text(
        '{"suggestions": {"1": ',
        encoding="utf-8",
    )
    assert len(diagrams.read_diagrams(run)["suggestions"]) == 1


def test_a_review_without_a_record_is_still_drawn(tmp_path):
    run = _run(tmp_path)
    _references(run)
    _review(
        run,
        "abc12345",
        [_measurement("1", 3.0)],
        ablation="no_timing",
    )
    for path in (run / "records").glob("*.json"):
        path.unlink()
    point = diagrams.read_diagrams(run)["suggestions"][0]
    assert point["ablation"] == "no_timing"
    assert point["repetition"] is None


def test_every_chart_is_better_when_higher(tmp_path):
    # The page picks a generation's best as its largest value; a metric
    # where lower is better would be drawn with its worst suggestion.
    run = _run(tmp_path)
    _references(run)
    _review(
        run,
        "abc12345",
        [
            _measurement(
                "1",
                10.0,
                300 * MEBIBYTE,
            ),
            _measurement(
                "2",
                1.0,
                50 * MEBIBYTE,
            ),
        ],
    )
    heavy_point, lean_point = diagrams.read_diagrams(run)["suggestions"]
    for metric in diagrams.METRICS:
        lean = lean_point["values"][metric["id"]]
        heavy = heavy_point["values"][metric["id"]]
        assert lean is not None and heavy is not None and not math.isnan(lean)
        assert lean >= heavy, metric["id"]
