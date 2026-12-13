"""p03051 (diverta 2019 E, XOR Partitioning): how many ways to cut A into
pieces of equal XOR, modulo 10^9 + 7.

Input: N, then A_1 .. A_N on one line.
Constraints: 1 <= N <= 5 * 10^5, 0 <= A_i < 2^20.

Step 0 has N at its limit; each step halves N. The seed picks one of three
shapes: uniform values, whose total XOR is almost never zero and whose
prefixes rarely repeat; small values (below 4) with the total XOR forced to
zero, the case that sums over every possible beauty; and small values left
as drawn. The answers range from 0 to large residues.
"""

import random

STEPS = 17
LIMIT = 500000
VALUE_LIMIT = 1 << 20


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    shape = seed % 3
    top = VALUE_LIMIT if shape == 0 else 4
    values = [random_source.randrange(top) for _ in range(length)]
    if shape == 1:
        total = 0
        for value in values[:-1]:
            total ^= value
        values[-1] = total
    return f"{length}\n{' '.join(map(str, values))}\n"
