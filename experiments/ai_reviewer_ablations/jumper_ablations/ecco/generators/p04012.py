"""p04012 (ABC044 B, Beautiful Strings): whether every letter occurs an even
number of times.

Input: w.
Constraints: 1 <= |w| <= 100; w consists of lowercase letters.

The input has a fixed size, so there is a single step. Even seeds shuffle
letters taken in pairs ("Yes"); odd seeds draw letters at random, almost
always "No".
"""

import random
import string

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    if seed % 2 == 0:
        letters = random_source.choices(string.ascii_lowercase, k=random_source.randint(1, 50)) * 2
        random_source.shuffle(letters)
    else:
        letters = random_source.choices(string.ascii_lowercase, k=random_source.randint(1, 100))
    return "".join(letters) + "\n"
