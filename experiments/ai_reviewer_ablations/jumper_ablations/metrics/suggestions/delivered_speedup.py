"""Delivered speedup: what the pipeline hands back, failures included.

Every suggestion counts. A correct one counts at its measured speedup; one
that crashed, computed something else, timed out or was never timed counts
as 1.0 - the check rejects it and the user keeps the original cell, which
is exactly as fast as before. That is the number to quote for "the pipeline
speeds code up by N": `correctness_conditioned_speedup` answers "how good
are the rewrites that worked" and, by leaving the rest out, reads high by
as much as the preset fails.

What it does not count is a generation that has no records at all. The
reviewer answering without context is dropped upstream as missing (see
`drop_empty_context`), and so is a pass whose prefix could not run: neither
measured the model, so neither is scored as its failure.

A correct suggestion slower than the original keeps its measured value
below 1. Rejecting it as well would assume the user benchmarks every
rewrite before adopting it, which the pipeline does not promise.
"""

from jumper_ablations.metrics.base import (
    CATEGORY_SUGGESTIONS,
    METHOD_DETERMINISTIC,
    SCOPE_CELL,
    DeterministicMetric,
    MetricSpec,
)
from jumper_ablations.metrics.correctness import is_correct_in
from jumper_ablations.metrics.verdicts import ordered_verdicts
from jumper_ablations.statistics import geometric_mean, median, rate

# What a rejected suggestion is worth: the original cell, unchanged.
FALLBACK_SPEEDUP = 1.0


def delivered_speedups_in(context, record) -> list[tuple[float, bool]]:
    """Per suggestion: what it delivered, and whether it was adopted.

    An adopted suggestion delivers its measured speedup, a rejected one the
    fallback. The flag is kept beside the value because a correct rewrite
    can measure exactly 1.0 and must not be counted as rejected.
    """
    delivered = []
    for verdict in ordered_verdicts(record):
        speedup = verdict.speedup
        adopted = (
            is_correct_in(context, record, verdict)
            and speedup is not None
            and speedup > 0
        )
        delivered.append((speedup if adopted else FALLBACK_SPEEDUP, adopted))
    return delivered


class DeliveredSpeedup(DeterministicMetric):
    spec = MetricSpec(
        id="delivered_speedup",
        display_name="Delivered Speedup (failures count as 1x)",
        value_names={
            "geometric_mean_speedup": "Geo-mean delivered speedup",
            "median_speedup": "Median delivered speedup",
            "fallback_share": "Share kept as original",
        },
        category=CATEGORY_SUGGESTIONS,
        evaluation_method=METHOD_DETERMINISTIC,
        scope=SCOPE_CELL,
        reported_values=(
            "geometric_mean_speedup",
            "median_speedup",
            "fallback_share",
            "suggestions",
        ),
        description=(
            "Geometric mean and median speedup over every suggestion, with "
            "each one that is not correct and timed counted as 1.0: the "
            "original cell the user keeps when the rewrite is rejected."
        ),
        supporting_values=("suggestions",),
        ratio_values=(
            "geometric_mean_speedup",
            "median_speedup",
        ),
    )

    def compute(self, context, parameters: dict) -> dict:
        delivered = [
            pair
            for record in context.primary_benchmarks()
            for pair in delivered_speedups_in(context, record)
        ]
        values = [value for value, _ in delivered]
        rejected = sum(not adopted for _, adopted in delivered)

        return {
            "geometric_mean_speedup": geometric_mean(values),
            "median_speedup": median(values),
            "fallback_share": rate(rejected, len(values)),
            "suggestions": len(values),
        }
