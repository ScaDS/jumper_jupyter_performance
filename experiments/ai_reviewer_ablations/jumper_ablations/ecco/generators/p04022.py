"""p04022 (AGC003 D, Anticube): the most numbers that can be circled with no
two circled ones multiplying to a cube.

Input: N, then s_1 .. s_N one per line.
Constraints: 1 <= N <= 10^5, 1 <= s_i <= 10^10.

Step 0 has N at its limit; each step halves N. Factoring each number up to
its cube root is the work. A number is a cube-free core times a cube; cores
come from a pool of products of small primes, each with its complement (the
core that completes it to a cube), so conflicting pairs are common. One
number in four is uniform instead, which brings large prime factors in.
"""

import random

STEPS = 16
LIMIT = 100000
VALUE_LIMIT = 10**10
PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47)


def _core_pair(random_source: random.Random) -> tuple[int, int]:
    """A cube-free number and the one that completes it to a cube."""
    core, complement = 1, 1
    for prime in random_source.sample(PRIMES, random_source.randint(0, 4)):
        power = random_source.randint(1, 2)
        if core * prime**power > VALUE_LIMIT or complement * prime ** (3 - power) > VALUE_LIMIT:
            break
        core *= prime**power
        complement *= prime ** (3 - power)
    return core, complement


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    cores = []
    for _ in range(max(1, length // 20)):
        cores.extend(_core_pair(random_source))
    values = []
    for _ in range(length):
        if random_source.random() < 0.25:
            values.append(random_source.randint(1, VALUE_LIMIT))
            continue
        core = random_source.choice(cores)
        root = random_source.randint(1, max(1, round((VALUE_LIMIT // core) ** (1 / 3))))
        while core * root**3 > VALUE_LIMIT:
            root -= 1
        values.append(core * root**3)
    return f"{length}\n" + "\n".join(map(str, values)) + "\n"
