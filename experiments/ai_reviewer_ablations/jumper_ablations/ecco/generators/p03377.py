"""p03377 (ABC094 A, Cats and Dogs): whether exactly X of A known cats and B
unknown animals can be cats.

Input: "A B X".
Constraints: 1 <= A <= 100, 1 <= B <= 100, 1 <= X <= 200.

The input has a fixed size, so there is a single step. Each number is
uniform, so "YES" and "NO" both occur.
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    return f"{random_source.randint(1, 100)} {random_source.randint(1, 100)} {random_source.randint(1, 200)}\n"
