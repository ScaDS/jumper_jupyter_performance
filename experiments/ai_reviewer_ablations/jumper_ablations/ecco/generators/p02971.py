"""p02971 (ABC134 C, Exception Handling): for each i, the maximum of the
sequence without A_i.

Input: N, then A_1 .. A_N one per line.
Constraints: 2 <= N <= 200000, 1 <= A_i <= 200000.

Step 0 has N at its limit; each step halves N. Odd seeds repeat the maximum,
so every line is the maximum; even seeds have a single one, so one line is
the second largest value instead.
"""

import random

STEPS = 17
LIMIT = 200000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(2, LIMIT >> step)
    values = [random_source.randint(1, LIMIT - 1) for _ in range(length)]
    top = max(values) + 1
    places = random_source.sample(range(length), 2 if seed % 2 else 1)
    for place in places:
        values[place] = top
    return f"{length}\n" + "\n".join(map(str, values)) + "\n"
