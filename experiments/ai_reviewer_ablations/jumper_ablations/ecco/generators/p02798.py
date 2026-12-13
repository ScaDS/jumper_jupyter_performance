"""p02798 (Keyence 2020 D, Swap and Flip): the fewest swap-and-flip moves to
make the face-up numbers non-decreasing, or -1.

Input: N, then A_1 .. A_N, then B_1 .. B_N, each on one line.
Constraints: 1 <= N <= 18; 1 <= A_i, B_i <= 50.

Solutions are exponential in N, so step 0 has N = 18 and each step takes one
card away, which halves the work. The seed sets the range the numbers are
drawn from - up to 5, 20 or 50 - since narrow ranges are more often
solvable, and both -1 and move counts occur.
"""

import random

STEPS = 17
LIMIT = 18
RANGES = (5, 20, 50)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    cards = max(1, LIMIT - step)
    top = RANGES[seed % len(RANGES)]
    red = " ".join(str(random_source.randint(1, top)) for _ in range(cards))
    blue = " ".join(str(random_source.randint(1, top)) for _ in range(cards))
    return f"{cards}\n{red}\n{blue}\n"
