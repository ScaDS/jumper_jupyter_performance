"""The CodeNet spectrum of one problem at one generator step, measured once.

ECCO's Runtime % and Memory % rank a program among every accepted submission
to its problem. The generated usecases of one problem differ in how many of
the step's inputs they run, not in which, so one measurement of a submission
over the first M inputs - input by input - answers for every usecase that
runs ``count <= M`` of them: its time is the sum of the first ``count``, its
peak the peak after them.

The measurement is cut off at the usecase's own timeout. A suggestion that
needs longer than that has failed anyway, so a submission still running then
is slower than anything it is compared with, and is recorded as a timeout -
which Runtime % counts as slower than every suggestion. Only the inputs it
finished are kept, and a usecase that runs no more than those still gets its
real time.
"""

from __future__ import annotations

import concurrent.futures
from pathlib import Path

from pydantic import BaseModel, Field

from jumper_ablations.verification.scaled_inputs import measure_script
from jumper_ablations.verification.schema import (
    STATUS_FAILED,
    STATUS_OK,
    STATUS_TIMEOUT,
    Measurement,
)

POPULATIONS_DIRECTORY = "populations"


class PopulationEntry(BaseModel):
    """One submission over the step's inputs, as far as it got."""

    submission: str
    status: str
    error: str = ""
    seconds: list[float] = Field(default_factory=list)
    # The process's peak resident set after each input, so the value at
    # ``count - 1`` is the peak over the first ``count``.
    peak_memory_bytes: list[int] = Field(default_factory=list)
    digests: list[str] = Field(default_factory=list)


class Population(BaseModel):
    problem: str
    step: int
    inputs: int
    timeout_s: float
    entries: list[PopulationEntry] = Field(default_factory=list)


def population_path(directory: Path, problem: str, step: int) -> Path:
    return Path(directory) / POPULATIONS_DIRECTORY / f"{problem}-step_{step}.json"


def measure_population(
    problem: str,
    step: int,
    submissions: list[Path],
    inputs: list[Path],
    timeout_s: float,
    parallel: int,
    memory_limit_bytes: int | None = None,
) -> Population:
    """Every submission over *inputs*, *parallel* processes at a time."""

    def one(path: Path) -> PopulationEntry:
        run = measure_script(
            path.stem,
            path.read_text(encoding="utf-8", errors="replace"),
            inputs,
            timeout_s,
            memory_limit_bytes,
        )
        return PopulationEntry(
            submission=path.stem,
            status=run.measurement.status,
            error=run.measurement.error[-500:],
            seconds=[row["time_s"] for row in run.inputs],
            peak_memory_bytes=[row["peak_memory_bytes"] for row in run.inputs],
            digests=run.digests,
        )

    with concurrent.futures.ThreadPoolExecutor(parallel) as pool:
        entries = list(pool.map(one, submissions))
    return Population(
        problem=problem,
        step=step,
        inputs=len(inputs),
        timeout_s=timeout_s,
        entries=entries,
    )


def spectrum_for(
    population: Population,
    count: int,
    expected: list[str],
) -> list[Measurement]:
    """The population as one usecase running the first *count* inputs sees it.

    *expected* is the fingerprint of the right answer to each of those
    inputs; a submission is correct when it matches on every one.
    """
    measurements = []
    for entry in population.entries:
        if len(entry.seconds) >= count:
            measurements.append(
                Measurement(
                    label=entry.submission,
                    status=STATUS_OK,
                    time_s=sum(entry.seconds[:count]),
                    peak_memory_bytes=entry.peak_memory_bytes[count - 1],
                    correct=entry.digests[:count] == expected[:count],
                )
            )
        elif entry.status == STATUS_TIMEOUT:
            measurements.append(
                Measurement(label=entry.submission, status=STATUS_TIMEOUT)
            )
        else:
            measurements.append(
                Measurement(
                    label=entry.submission,
                    status=STATUS_FAILED if entry.status == STATUS_OK else entry.status,
                    error=entry.error,
                )
            )
    return measurements

