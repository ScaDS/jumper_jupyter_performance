"""p03700 (ABC063 D, Widespread): the fewest explosions, each dealing A to
its centre and B to every other monster, that vanish all monsters.

Input: "N A B", then h_1 .. h_N one per line.
Constraints: 1 <= N <= 10^5, 1 <= B < A <= 10^9, 1 <= h_i <= 10^9.

Step 0 has N at its limit; each step halves N, and a binary search over the
count pays N per probe. A and B are drawn so that A - B ranges from 1 to
most of A, which moves the answer by orders of magnitude.
"""

import random

STEPS = 16
LIMIT = 100000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    monsters = max(1, LIMIT >> step)
    centre = random_source.randint(2, VALUE_LIMIT)
    other = random_source.randint(1, centre - 1)
    healths = [random_source.randint(1, VALUE_LIMIT) for _ in range(monsters)]
    return f"{monsters} {centre} {other}\n" + "\n".join(map(str, healths)) + "\n"
