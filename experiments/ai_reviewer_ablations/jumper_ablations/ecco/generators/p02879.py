"""p02879 (ABC144 A, 9x9): A * B when both are between 1 and 9, else -1.

Input: "A B".
Constraints: 1 <= A, B <= 20.

The input has a fixed size, so there is a single step. Both numbers are
uniform over their range, so both kinds of answer occur.
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    return f"{random_source.randint(1, 20)} {random_source.randint(1, 20)}\n"
