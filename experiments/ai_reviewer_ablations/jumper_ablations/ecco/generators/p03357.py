"""p03357 (ARC097 E, Sorted and Sorted): the fewest adjacent swaps that sort
the white balls and the black balls by their numbers.

Input: N, then 2N lines "c a".
Constraints: 1 <= N <= 2000; c is W or B, 1 <= a <= N; every (c, a) occurs
once.

Solutions are a dynamic program over N^2 states, so step 0 has N = 2000 and
each step divides N by the square root of two, which halves the work. The
balls are in random order, so the answer differs between seeds.
"""

import random

STEPS = 20
LIMIT = 2000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    count = max(1, round(LIMIT / 2 ** (step / 2)))
    balls = [(colour, number) for colour in "WB" for number in range(1, count + 1)]
    random_source.shuffle(balls)
    return f"{count}\n" + "\n".join(f"{colour} {number}" for colour, number in balls) + "\n"
