"""p03386 (ABC093 B, Small and Large Integers): the K smallest and K largest
integers between A and B.

Input: "A B K".
Constraints: 1 <= A <= B <= 10^9, 1 <= K <= 100.

The answer is at most 200 numbers, but a solution that lists every integer
from A to B pays for B - A. Step 0 draws B - A from the upper half of
[0, 10^9 - 1]; each step halves that range. K is uniform, so the smallest
steps also cover B - A < 2K, where every integer is printed.
"""

import random

STEPS = 30
LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = (LIMIT - 1) >> step
    span = random_source.randint(bound // 2, bound)
    low = random_source.randint(1, LIMIT - span)
    return f"{low} {low + span} {random_source.randint(1, 100)}\n"
