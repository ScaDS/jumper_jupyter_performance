"""p02875 (AGC040 C, Neither AB nor BA): how many strings of A, B and C of
even length N can be erased pair by pair, never erasing AB or BA, modulo
998244353.

Input: N.
Constraints: 2 <= N <= 10^7, N is even.

Step 0 draws an even N from the upper half of [2, 10^7]; each step halves
that range. Factorial tables and the sum over them are linear in N.
"""

import random

STEPS = 16
LIMIT = 10**7


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    half = max(1, (LIMIT >> step) // 2)
    return f"{2 * random_source.randint(half // 2 + 1, half)}\n"
