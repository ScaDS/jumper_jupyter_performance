"""p03090 (AGC032 B, Balanced Neighbors): a connected simple graph on N
vertices in which every vertex's neighbours have the same index sum.

Input: N.
Constraints: 3 <= N <= 100.

The input has a fixed size, so there is a single step; N is uniform over its
range. Any such graph is accepted, so two correct programs may print
different graphs - their answers are comparable only when they build the
same one.
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    return f"{random_source.randint(3, 100)}\n"
