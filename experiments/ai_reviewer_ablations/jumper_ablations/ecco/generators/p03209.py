"""p03209 (ABC115 D, Christmas): how many patties are in the bottom X layers
of a level-N burger.

Input: "N X".
Constraints: 1 <= N <= 50; 1 <= X <= the layers of a level-N burger,
2^(N + 2) - 3.

A level-N burger is two level-(N - 1) ones and three layers, so step 0 has
N = 50 and each step lowers N by one, which halves the work of a solution
that walks the burger. X is uniform over the layers there are.
"""

import random

STEPS = 50
LIMIT = 50


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    level = max(1, LIMIT - step)
    layers = 2 ** (level + 2) - 3
    return f"{level} {random_source.randint(1, layers)}\n"
