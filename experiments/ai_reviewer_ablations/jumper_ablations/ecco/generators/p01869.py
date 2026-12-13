"""p01869 (JAG Spring Contest 2015 E, Powerful Cards): the most factors n
splits into when every factor is a good number, one written with the digits
2 and 8 only; -1 if there is no such split.

Input: one integer n.
Constraints: 1 <= n <= 10^18.

A search over factorisations pays for how many good numbers divide n and how
deep their products go, so n is a product of good numbers, mostly small ones,
which make the deepest products, built until the bound would be passed.
Step 0 bounds n by 10^18; each step divides the bound by 8. One seed in three
starts the product from 5, which no good number is divisible by, so -1
occurs too.
"""

import itertools
import random

STEPS = 16
LIMIT = 10**18
GOOD = sorted(
    int("".join(digits))
    for length in range(1, 5)
    for digits in itertools.product("28", repeat=length)
)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = LIMIT >> (3 * step)
    number = 5 if seed % 3 == 2 and bound >= 5 else 1
    misses = 0
    while misses < 8:
        good = GOOD[random_source.randrange(random_source.randint(1, len(GOOD)))]
        if number * good > bound:
            misses += 1
            continue
        number *= good
    return f"{number}\n"
