"""Seed the random-number generators a replay can reach, so runs repeat.

An unseeded notebook draws its data, its initial weights and its exploration
from entropy, so two replays of the very same code bind different results - and
a correctness check then has nothing to hold a variant to but the noise. Seeding
every replay the same way removes that noise at its source, which is cheaper
and sharper than any tolerance wide enough to swallow it.

The seed travels as an environment variable rather than as generated source:
every replay mode starts its interpreter from the strategy's ``child_env``, so
one variable reaches the full replay's script, the dill checkpoint and restore,
and the fork zygote with each child it forks, without each script builder
having to thread a value through.

It is applied twice. Before the prefix, so data the notebook generates there is
the same in every replay. And again right before the cell under test, so that
cell starts from the same generator state whatever the prefix did - a fork
child and a restored checkpoint reach the cell by different roads than the full
replay, and this is what makes them agree.

Deterministic GPU kernels are deliberately not forced: they are often slower,
and a benchmark that switched them on would be timing a different program than
the one the user runs. Whatever nondeterminism remains is what the noise band
the orchestrator measures is for.
"""
import importlib.util
import os
import random
import sys

SEED_ENV = "JUMPER_BENCHMARK_SEED"


def seed_from_env() -> int | None:
    """The seed this replay was asked to use, or None when seeding is off."""
    value = os.environ.get(SEED_ENV, "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def env_for(seed: int | None) -> dict:
    """The environment entries that ask a replay to seed with *seed*."""
    return {} if seed is None else {SEED_ENV: str(int(seed))}


def apply(seed: int | None = None) -> list[str]:
    """Seed every generator that is importable here; returns which were seeded.

    numpy is imported if it is installed, because its global generator seeds
    itself from entropy at import time and a prefix that imports it later would
    otherwise escape the seed. torch is only seeded once something has imported
    it: importing it here would cost seconds and gigabytes in every replay of a
    notebook that never uses it, and the second application - before the cell
    under test - comes after the prefix has imported whatever it needs.
    """
    if seed is None:
        seed = seed_from_env()
    if seed is None:
        return []

    seeded = ["random"]
    random.seed(seed)

    numpy = sys.modules.get("numpy")
    if numpy is None and importlib.util.find_spec("numpy") is not None:
        import numpy
    if numpy is not None:
        numpy.random.seed(seed % 2**32)
        seeded.append("numpy")

    torch = sys.modules.get("torch")
    if torch is not None:
        torch.manual_seed(seed)
        seeded.append("torch")

    return seeded
