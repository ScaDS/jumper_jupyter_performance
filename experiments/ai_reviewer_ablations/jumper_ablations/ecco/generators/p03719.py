"""p03719 (ABC061 A, Between Two Integers): whether A <= C <= B.

Input: "A B C".
Constraints: -100 <= A, B, C <= 100.

The input has a fixed size, so there is a single step. Even seeds draw C
between A and B ("Yes"); odd seeds draw all three at random, mostly "No".
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    low = random_source.randint(-100, 100)
    high = random_source.randint(-100, 100)
    if seed % 2 == 0:
        low, high = min(low, high), max(low, high)
        middle = random_source.randint(low, high)
    else:
        middle = random_source.randint(-100, 100)
    return f"{low} {high} {middle}\n"
