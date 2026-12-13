"""p02973 (ABC134 E, Sequence Decomposing): fewest colours so that each colour
is a strictly increasing subsequence.

Input: N, then A_1 ... A_N one per line.
Constraints: 1 <= N <= 10^5, 0 <= A_i <= 10^9, all integers.

Step 0 has N at its limit; each step halves N. Seeds cycle through uniform
values, a mostly decreasing sequence (an answer near N) and few distinct
values (many repeats), so the answers spread.
"""

import random

STEPS = 12
LIMIT = 100000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    rng = random.Random(seed)
    length = max(1, LIMIT >> step)
    kind = seed % 3
    if kind == 0:
        values = [rng.randint(0, VALUE_LIMIT) for _ in range(length)]
    elif kind == 1:
        values = sorted((rng.randint(0, VALUE_LIMIT) for _ in range(length)), reverse=True)
        for _ in range(length // 20):
            left = rng.randrange(length)
            right = rng.randrange(length)
            values[left], values[right] = values[right], values[left]
    else:
        distinct = [rng.randint(0, VALUE_LIMIT) for _ in range(50)]
        values = [rng.choice(distinct) for _ in range(length)]
    return f"{length}\n" + "\n".join(map(str, values)) + "\n"
