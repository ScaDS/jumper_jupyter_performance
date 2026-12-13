"""p03212 (ABC114 C, 755): how many numbers up to N are written with the
digits 7, 5 and 3, each at least once, and no others.

Input: N.
Constraints: 1 <= N < 10^9.

Step 0 draws N from the upper half of [1, 10^9 - 1]; each step halves that
range. A search over such numbers pays for how many lie below N.
"""

import random

STEPS = 24
LIMIT = 10**9 - 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = max(1, LIMIT >> step)
    return f"{random_source.randint(bound // 2 + 1, bound)}\n"
