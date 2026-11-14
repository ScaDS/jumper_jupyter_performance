"""What the Diagrams page plots: every verified program of a run, placed
between the two human programs of its pair.

`cli.verify` measures the human slow submission, the human fast one and every
suggestion on the same inputs, under the same limits, one after another. Their
ratios are therefore the only numbers in a run that can be read against each
other across problems; the benchmark inside a pass uses a different harness
and is deliberately not mixed in here.

A pure function of the run directory, like `model`: no HTTP, and no import of
the experiment package. The definitions follow the metrics that report the
same quantities in `summary.csv` - a point on a diagram and a number in the
table mean the same thing.
"""

from __future__ import annotations

import math
from pathlib import Path

from monitor.model import (
    _load_json,
    as_int,
    as_mapping,
    as_sequence,
    read_meta,
    slug,
)

ORIGINAL = "original"
HUMAN_FAST = "human_fast"
STATUS_OK = "ok"
STATUS_TIMEOUT = "timeout"
REFERENCES_FILE = "references.json"

TIME = "time_s"
MEMORY = "peak_memory_bytes"

# A suggestion is one of three things, and only the first is in a metric.
VERDICT_CORRECT = "correct"
VERDICT_WRONG = "wrong"
VERDICT_FAILED = "failed"

# One chart each. Every value is a ratio or a rank against the pair's own
# programs, so problems whose human slow submissions run 20 s and 33 s share
# one axis, and every one of them is better when higher - which is what lets
# the page pick a generation's best without knowing what the metric is.
METRICS = (
    {
        "id": "speedup",
        "title": "Speedup",
        "axis": "T(slow) / T(program)",
        "scale": "log",
        "hover_format": ".2f",
        "suffix": "×",
    },
    {
        "id": "memory_reduction",
        "title": "Memory reduction",
        "axis": "M(slow) / M(program)",
        "scale": "log",
        "hover_format": ".2f",
        "suffix": "×",
    },
    {
        "id": "runtime_percentile",
        "title": "Runtime %",
        "axis": "CodeNet submissions slower, %",
        "scale": "linear",
        "hover_format": ".1f",
        "suffix": "%",
        "range": [-3, 103],
    },
    {
        "id": "memory_percentile",
        "title": "Memory %",
        "axis": "CodeNet submissions using more memory, %",
        "scale": "linear",
        "hover_format": ".1f",
        "suffix": "%",
        "range": [-3, 103],
    },
    {
        "id": "speedup_share",
        "title": "Share of the human speedup",
        "axis": "log speedup / log human speedup",
        "scale": "linear",
        "hover_format": ".0%",
        "suffix": "",
        "tick_format": ".0%",
    },
)


def read_diagrams(run: Path) -> dict:
    """Every verified program of *run*, with the value it has on each chart."""
    run = Path(run)
    meta = read_meta(run)
    suite = as_mapping(meta.get("suite"))
    manifests = as_mapping(meta.get("usecases"))
    usecase_ids = [str(one) for one in as_sequence(suite.get("usecases"))]
    presets = [str(one) for one in as_sequence(suite.get("ablations"))]
    reviews = _review_identities(run)

    usecases = []
    suggestions = []
    for usecase_id in usecase_ids:
        directory = run / "verification" / slug(usecase_id)
        title = as_mapping(manifests.get(usecase_id)).get("title") or usecase_id
        references = as_mapping(_load_json(directory / REFERENCES_FILE, {}))
        if not references:
            usecases.append(
                {"id": usecase_id, "title": title, "verified": False}
            )
            continue

        entries = as_mapping(references.get("entries"))
        population = as_sequence(references.get("population"))
        scale = _Scale(
            as_mapping(entries.get(ORIGINAL)),
            as_mapping(entries.get(HUMAN_FAST)),
            {field: _spectrum(population, field) for field in (TIME, MEMORY)},
        )
        usecases.append(
            {
                "id": usecase_id,
                "title": title,
                "verified": True,
                "submissions": len(scale.spectra[TIME]),
                "references": {
                    "slow": scale.place(scale.slow),
                    "fast": scale.place(scale.fast),
                },
            }
        )

        for path in sorted(directory.glob("*.json")):
            if path.name == REFERENCES_FILE:
                continue
            review = as_mapping(_load_json(path, {}))
            if not review:
                # Half-written by a verify that is still running.
                continue
            reviewer_run_id = str(review.get("reviewer_run_id") or path.stem)
            identity = reviews.get(reviewer_run_id, {})
            ablation = str(
                identity.get("ablation") or review.get("ablation") or ""
            )
            if ablation and ablation not in presets:
                presets.append(ablation)
            measured = as_mapping(review.get("suggestions"))
            for label in sorted(measured, key=lambda one: as_int(one, 0)):
                measurement = as_mapping(measured[label])
                suggestions.append(
                    {
                        "usecase": usecase_id,
                        "ablation": ablation,
                        "repetition": identity.get("repetition"),
                        "generation": identity.get("generation"),
                        "reviewer_run_id": reviewer_run_id,
                        "record_id": identity.get("record_id"),
                        "label": str(label),
                        "title": identity.get("titles", {}).get(str(label), ""),
                        "verdict": _verdict(measurement),
                        "error": str(measurement.get("error") or "")[-300:],
                        **scale.place(measurement),
                    }
                )

    return {
        "run": run.name,
        "metrics": list(METRICS),
        "presets": presets,
        "usecases": usecases,
        "suggestions": suggestions,
    }


class _Scale:
    """One pair's yardsticks: its two human programs and its population."""

    def __init__(self, slow: dict, fast: dict, spectra: dict):
        self.slow = slow
        self.fast = fast
        self.spectra = spectra

    def place(self, measurement: dict) -> dict:
        """The program's own numbers and where they put it on each chart."""
        time_s = _positive(measurement.get(TIME))
        memory = _positive(measurement.get(MEMORY))
        slow_time = _positive(self.slow.get(TIME))
        fast_time = _positive(self.fast.get(TIME))
        return {
            TIME: time_s,
            MEMORY: memory,
            "values": {
                "speedup": _ratio(slow_time, time_s),
                "memory_reduction": _ratio(
                    _positive(self.slow.get(MEMORY)),
                    memory,
                ),
                "runtime_percentile": _percentile(self.spectra[TIME], time_s),
                "memory_percentile": _percentile(self.spectra[MEMORY], memory),
                "speedup_share": _share_of_gain(
                    slow_time,
                    fast_time,
                    time_s,
                ),
            },
        }


def _review_identities(run: Path) -> dict:
    """Where each review sits in the grid, by reviewer run id.

    A verification file names its review but not the repetition or the
    generation it came from, and "the best of each generation" needs both.
    The review record has them, and the titles the suggestions were given.
    """
    found = {}
    for path in sorted((run / "records").glob("*__review__*.json")):
        record = as_mapping(_load_json(path, {}))
        identity = as_mapping(record.get("identity"))
        reviewer_run_id = identity.get("reviewer_run_id")
        if not reviewer_run_id:
            continue
        titles = {}
        outputs = as_mapping(record.get("outputs"))
        for suggestion in as_sequence(outputs.get("suggestions")):
            suggestion = as_mapping(suggestion)
            index = str(suggestion.get("index"))
            titles[index] = str(suggestion.get("title") or "")
        found[str(reviewer_run_id)] = {
            "ablation": identity.get("ablation"),
            "repetition": identity.get("repetition"),
            "generation": identity.get("generation"),
            "record_id": identity.get("record_id"),
            "titles": titles,
        }
    return found


def _verdict(measurement: dict) -> str:
    ran = _positive(measurement.get(TIME)) is not None
    if measurement.get("status") != STATUS_OK or not ran:
        return VERDICT_FAILED
    if measurement.get("correct") is True:
        return VERDICT_CORRECT
    return VERDICT_WRONG


def _spectrum(population: list, field: str) -> list[float]:
    """The population's values of *field*, a timeout counted as infinite.

    The same spectrum `runtime_percentile` ranks against: a submission that
    crashes or answers wrongly is not a point on it.
    """
    values = []
    for entry in population:
        entry = as_mapping(entry)
        if entry.get("status") == STATUS_TIMEOUT:
            values.append(math.inf)
        elif entry.get("status") == STATUS_OK and entry.get("correct") is True:
            value = _positive(entry.get(field))
            if value is not None:
                values.append(value)
    return values


def _percentile(values: list[float], own: float | None) -> float | None:
    """Percentage of *values* strictly above *own*."""
    if own is None or not values:
        return None
    return 100.0 * sum(1 for value in values if value > own) / len(values)


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None:
        return None
    return numerator / denominator


def _share_of_gain(
    slow: float | None,
    fast: float | None,
    own: float | None,
) -> float | None:
    """``log(slow / own) / log(slow / fast)``: 0 at slow, 1 at the human."""
    if slow is None or fast is None or own is None:
        return None
    whole = math.log(slow / fast)
    if abs(whole) < 1e-9:
        # No corridor to measure a share of.
        return None
    return math.log(slow / own) / whole


def _positive(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None
