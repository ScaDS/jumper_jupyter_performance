"""p03607 (ABC073 C, Write and Erase): how many numbers are left on the
sheet after each announced number toggles its presence.

Input: N, then A_1 .. A_N one per line.
Constraints: 1 <= N <= 100000, 1 <= A_i <= 10^9.

Step 0 has N at its limit; each step halves N. Numbers are drawn from a pool
whose size the seed sets - a tenth, a half or all of N - so numbers repeat
and the answer differs.
"""

import random

STEPS = 16
LIMIT = 100000
VALUE_LIMIT = 10**9
POOLS = (10, 2, 1)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    pool = [
        random_source.randint(1, VALUE_LIMIT)
        for _ in range(max(1, length // POOLS[seed % len(POOLS)]))
    ]
    values = random_source.choices(pool, k=length)
    return f"{length}\n" + "\n".join(map(str, values)) + "\n"
