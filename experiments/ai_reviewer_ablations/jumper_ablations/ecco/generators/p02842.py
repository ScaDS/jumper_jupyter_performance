"""p02842 (Sumitomo Mitsui Trust Bank 2019 B, Tax Rate): the price X before
an 8 percent tax that gives the paid N, or ":(".

Input: N.
Constraints: 1 <= N <= 50000.

floor(1.08 X) grows by at least one per X, so an X is unique when it exists
and every solution prints the same answer. Step 0 draws N from the upper
half of [1, 50000]; each step halves that range, which is what a loop over
candidate prices pays for. Even seeds draw an N some price reaches, odd
seeds one no price does.
"""

import random

STEPS = 12
LIMIT = 50000


def _reached(paid: int) -> bool:
    """Whether some integer price X has floor(X * 108 / 100) == paid."""
    price = paid * 100 // 108
    return any((candidate * 108) // 100 == paid for candidate in range(max(1, price - 1), price + 3))


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = max(1, LIMIT >> step)
    wanted = seed % 2 == 0
    candidates = [
        paid for paid in range(bound // 2 + 1, bound + 1) if _reached(paid) == wanted
    ]
    return f"{random_source.choice(candidates)}\n"
