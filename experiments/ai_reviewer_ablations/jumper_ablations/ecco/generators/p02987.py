"""p02987 (ABC132 A, Fifty-Fifty): whether a four-letter string has exactly
two letters, each twice.

Input: S.
Constraints: |S| = 4; S consists of uppercase English letters.

The input has a fixed size, so there is a single step. Even seeds shuffle two
letters twice each ("Yes"); odd seeds draw four letters at random, which is
almost always "No".
"""

import random
import string

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    if seed % 2 == 0:
        letters = random_source.sample(string.ascii_uppercase, 2) * 2
        random_source.shuffle(letters)
    else:
        letters = random_source.choices(string.ascii_uppercase, k=4)
    return "".join(letters) + "\n"
