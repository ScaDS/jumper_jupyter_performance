"""p03465 (AGC020 C, Median Sum): the median of the sums of all non-empty
subsequences.

Input: N, then A_1 .. A_N on one line.
Constraints: 1 <= N <= 2000, 1 <= A_i <= 2000.

A subset-sum table costs N times the sum of A, about N^2 times the largest
value, so step 0 has N and the value limit at 2000 and each step divides
both by the cube root of two, which halves the work.
"""

import random

STEPS = 30
LIMIT = 2000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    scale = 2 ** (step / 3)
    count = max(1, round(LIMIT / scale))
    top = max(1, round(LIMIT / scale))
    values = " ".join(str(random_source.randint(1, top)) for _ in range(count))
    return f"{count}\n{values}\n"
