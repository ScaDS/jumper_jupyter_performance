"""p02900 (ABC142 D, Disjoint Set of Common Divisors): how many pairwise
coprime common divisors of A and B can be chosen - one plus the number of
distinct primes of gcd(A, B).

Input: "A B".
Constraints: 1 <= A, B <= 10^12.

Trial division pays for the square root of the numbers, so step 0 bounds
them by 10^12 and each step divides the bound by four. The seed picks a
shape: a shared product of small primes; a shared prime near the bound,
which no divisor below the square root reveals; or two unrelated numbers,
whose gcd is mostly 1.
"""

import random

STEPS = 16
LIMIT = 10**12
SMALL_PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)


def _is_prime(number: int) -> bool:
    if number < 2:
        return False
    for prime in SMALL_PRIMES:
        if number % prime == 0:
            return number == prime
    odd, twos = number - 1, 0
    while odd % 2 == 0:
        odd //= 2
        twos += 1
    for base in SMALL_PRIMES:
        power = pow(
            base,
            odd,
            number,
        )
        if power in (1, number - 1):
            continue
        for _ in range(twos - 1):
            power = power * power % number
            if power == number - 1:
                break
        else:
            return False
    return True


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    bound = max(2, LIMIT >> (2 * step))
    shape = seed % 3
    if shape == 0:
        shared = 1
        while True:
            prime = random_source.choice(SMALL_PRIMES)
            if shared * prime > bound // 2:
                break
            shared *= prime
        first = shared * random_source.randint(1, bound // shared)
        second = shared * random_source.randint(1, bound // shared)
    elif shape == 1:
        prime = random_source.randint(max(2, bound // 4), max(2, bound // 2))
        while not _is_prime(prime):
            prime += 1
        first = prime * random_source.randint(1, bound // prime)
        second = prime * random_source.randint(1, bound // prime)
    else:
        first = random_source.randint(bound // 2, bound)
        second = random_source.randint(bound // 2, bound)
    return f"{first} {second}\n"
