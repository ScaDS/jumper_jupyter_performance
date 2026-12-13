"""p02867 (Swaps): whether at most N - 2 swaps within A
make A_i <= B_i for every i.

Input: N, then A_1 .. A_N, then B_1 .. B_N, each on one line.
Constraints: 2 <= N <= 10^5, 1 <= A_i, B_i <= 10^9.

Step 0 has N at its limit; each step halves N. The seed picks one of four
shapes, so both answers occur and every branch of a solution is taken:
- slack: B is A with a random non-negative amount added, then shuffled - Yes;
- one cycle: B holds A's distinct values, each moved one rank up, so the only
  fit is a single N-cycle that takes N - 1 swaps - No;
- two cycles: the same, split into two cycles, N - 2 swaps - Yes;
- too small: A's largest value in B is replaced by one below A's smallest,
  so sorted A exceeds sorted B at the top - No.
Positions are shuffled the same way in A and B, which keeps the cycles.
"""

import random

STEPS = 16
LIMIT = 100000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    size = max(2, LIMIT >> step)
    shape = seed % 4
    values = sorted(random_source.sample(range(2, VALUE_LIMIT + 1), size))
    first = list(values)
    if shape == 0:
        second = [min(VALUE_LIMIT, value + random_source.randint(0, VALUE_LIMIT // size)) for value in values]
        random_source.shuffle(second)
    elif shape == 1:
        second = values[1:] + values[:1]
    elif shape == 2:
        split = random_source.randint(1, size - 1)
        second = values[1:split] + values[:1] + values[split + 1:] + values[split:split + 1]
    else:
        second = list(values)
        random_source.shuffle(second)
        second[second.index(values[-1])] = values[0] - 1
    order = list(range(size))
    random_source.shuffle(order)
    first = [first[position] for position in order]
    second = [second[position] for position in order]
    return f"{size}\n{' '.join(map(str, first))}\n{' '.join(map(str, second))}\n"
