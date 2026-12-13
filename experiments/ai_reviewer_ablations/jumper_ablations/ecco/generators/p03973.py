"""p03973 (CODE FESTIVAL 2016 Qual B, Greedy customers): the most products
sold when no customer may be left with no cash.

Input: N, then A_1 .. A_N one per line.
Constraints: 1 <= N <= 100000, 1 <= A_i <= 10^9.

The work of a solution depends on N, and for some on the amounts too: one
that sells to a customer one price step at a time loops A_i / P times. Step 0
has N and the amount limit at their limits; each step divides both by the
square root of two, which halves the work of the latter kind and divides
that of a linear one by the square root of two.
"""

import random

STEPS = 30
LIMIT = 100000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    scale = 2 ** (step / 2)
    customers = max(1, round(LIMIT / scale))
    top = max(1, round(VALUE_LIMIT / scale))
    amounts = [random_source.randint(1, top) for _ in range(customers)]
    return f"{customers}\n" + "\n".join(map(str, amounts)) + "\n"
