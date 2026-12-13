"""p03679 (ABC065 A, Expired?): delicious, safe or dangerous, from how long
before its best-by date food was bought (A) and eaten after buying (B).

Input: "X A B".
Constraints: 1 <= X, A, B <= 10^9.

The input has a fixed size, so there is a single step. Seed k mod 3 picks
the answer - B <= A is delicious, A < B <= A + X safe, B > A + X
dangerous - and the numbers are drawn to give it.
"""

import random

STEPS = 1
LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    answer = seed % 3
    if answer == 0:
        early = random_source.randint(1, LIMIT)
        return f"{random_source.randint(1, LIMIT)} {early} {random_source.randint(1, early)}\n"
    if answer == 1:
        tolerance = random_source.randint(1, LIMIT - 1)
        early = random_source.randint(1, LIMIT - 1)
        late = random_source.randint(early + 1, min(LIMIT, early + tolerance))
        return f"{tolerance} {early} {late}\n"
    tolerance = random_source.randint(1, LIMIT - 2)
    early = random_source.randint(1, LIMIT - tolerance - 1)
    late = random_source.randint(early + tolerance + 1, LIMIT)
    return f"{tolerance} {early} {late}\n"
