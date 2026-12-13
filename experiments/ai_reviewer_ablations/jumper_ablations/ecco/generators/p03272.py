"""p03272 (ABC107 A, Train): the position from the back of the i-th car of
an N-car train.

Input: "N i".
Constraints: 1 <= N <= 100, 1 <= i <= N.

The input has a fixed size, so there is a single step; N and i are uniform.
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    cars = random_source.randint(1, 100)
    return f"{cars} {random_source.randint(1, cars)}\n"
