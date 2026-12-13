"""p02624 (ABC172 D, Sum of Divisors): the sum of K * f(K) for K from 1 to
N, f(K) the number of divisors of K.

Input: N.
Constraints: 1 <= N <= 10^7.

Step 0 draws N from the upper half of [1, 10^7]; each step halves that range.
A sieve or a loop over multiples pays in proportion to N.
"""

import random

STEPS = 16
LIMIT = 10**7


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = max(1, LIMIT >> step)
    return f"{random_source.randint(bound // 2 + 1, bound)}\n"
