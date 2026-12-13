"""p02272 (ALDS1_5_B, Merge Sort): the sorted sequence and how many
comparisons the given merge sort makes.

Input: n, then n integers on one line.
Constraints: n <= 500000, 0 <= each element <= 10^9.

Step 0 has n at its limit; each step halves n. The comparison count depends
on n alone, so it is the sorted sequence that differs between seeds.
"""

import random

STEPS = 17
LIMIT = 500000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    values = " ".join(str(random_source.randint(0, VALUE_LIMIT)) for _ in range(length))
    return f"{length}\n{values}\n"
