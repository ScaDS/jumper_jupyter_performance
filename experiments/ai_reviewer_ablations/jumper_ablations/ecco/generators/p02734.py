"""p02734 (ABC159 F, Knapsack for All Segments): over every segment, the number
of subsequences summing to S, modulo 998244353.

Input: "N S", then A_1 ... A_N on one line.
Constraints: 1 <= N, S <= 3000, 1 <= A_i <= 3000, all integers.

The work is N * S. Step 0 has N = S = 3000; each step divides both by the
square root of two, which halves it. Values are drawn from [1, S], so that
every one of them can take part in a sum.
"""

import random

STEPS = 16
LIMIT = 3000


def generate_input(seed: int, step: int) -> str:
    rng = random.Random(seed)
    size = max(1, round(LIMIT / 2 ** (step / 2)))
    values = " ".join(str(rng.randint(1, size)) for _ in range(size))
    return f"{size} {size}\n{values}\n"
