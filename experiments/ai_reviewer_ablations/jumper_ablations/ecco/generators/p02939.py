"""p02939 (AGC037 A, Dividing a String): the most pieces S splits into with
no two neighbouring pieces equal.

Input: S.
Constraints: 1 <= |S| <= 2 * 10^5; S consists of lowercase English letters.

Step 0 has |S| at its limit; each step divides it by the square root of two,
which halves the work of a solution that slices the rest of S per piece.
The seed sets the alphabet - one, two, three or 26 letters - since equal
neighbours, the case the answer turns on, come from small alphabets.
"""

import random

STEPS = 29
LIMIT = 200000
ALPHABETS = ("a", "ab", "abc", "abcdefghijklmnopqrstuvwxyz")


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, round(LIMIT / 2 ** (step / 2)))
    alphabet = ALPHABETS[seed % len(ALPHABETS)]
    return "".join(random_source.choices(alphabet, k=length)) + "\n"
