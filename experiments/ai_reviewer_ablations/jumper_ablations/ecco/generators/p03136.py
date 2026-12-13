"""p03136 (ABC117 B, Polygon): whether sides L_1 .. L_N make a polygon - the
longest strictly shorter than the others together.

Input: N, then L_1 .. L_N on one line.
Constraints: 3 <= N <= 10, 1 <= L_i <= 100.

The input has a fixed size, so there is a single step. Even seeds draw every
side at random, which is mostly "Yes"; odd seeds draw short sides and one
that is at least their sum, which is "No".
"""

import random

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    count = random_source.randint(3, 10)
    if seed % 2 == 0:
        sides = [random_source.randint(1, 100) for _ in range(count)]
    else:
        sides = [random_source.randint(1, 100 // (count - 1)) for _ in range(count - 1)]
        sides.append(random_source.randint(sum(sides), 100))
        random_source.shuffle(sides)
    return f"{count}\n{' '.join(map(str, sides))}\n"
