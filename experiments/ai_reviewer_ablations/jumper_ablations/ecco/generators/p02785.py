"""p02785 (ABC153 C, Fennec vs Monster): the fewest attacks when at most K
monsters can be finished by a special move.

Input: "N K", then H_1 .. H_N on one line.
Constraints: 1 <= N <= 2 * 10^5, 0 <= K <= 2 * 10^5, 1 <= H_i <= 10^9.

Step 0 has N at its limit; each step halves N. K is drawn from [0, N], so
some inputs need no attack at all and most need many.
"""

import random

STEPS = 17
LIMIT = 200000
HEALTH_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    monsters = max(1, LIMIT >> step)
    specials = random_source.randint(0, monsters)
    healths = " ".join(str(random_source.randint(1, HEALTH_LIMIT)) for _ in range(monsters))
    return f"{monsters} {specials}\n{healths}\n"
