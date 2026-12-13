"""p03477 (ABC083 A, Libra): which way a balance tips with A and B on the
left pan and C and D on the right.

Input: "A B C D".
Constraints: 1 <= A, B, C, D <= 10.

The input has a fixed size, so there is a single step. The weights are
uniform, so all three answers occur.
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    return " ".join(str(random_source.randint(1, 10)) for _ in range(4)) + "\n"
