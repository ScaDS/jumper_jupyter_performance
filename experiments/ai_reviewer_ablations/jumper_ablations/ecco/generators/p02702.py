"""p02702 (ABC164 D, Multiple of 2019): how many substrings of a string of
digits 1 to 9 are multiples of 2019.

Input: S.
Constraints: 1 <= |S| <= 200000; S consists of digits 1 through 9.

Step 0 has |S| at its limit; each step halves it. Digits are uniform, so the
count differs from seed to seed.
"""

import random

STEPS = 15
LIMIT = 200000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    return "".join(random_source.choices("123456789", k=length)) + "\n"
