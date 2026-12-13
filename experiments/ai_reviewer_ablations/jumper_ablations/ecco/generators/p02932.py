"""p02932 (JSC 2019 Qual F, Candy Retribution): how many sequences of N
non-negative integers sum to between L and R and, sorted non-increasingly,
have equal M-th and (M+1)-th elements, modulo 10^9 + 7.

Input: "N M L R".
Constraints: 1 <= M < N <= 3 * 10^5, 1 <= L <= R <= 3 * 10^5.

Step 0 has N and R at their limits; each step halves both. M is drawn
log-uniformly from [1, N - 1], since sums over multiples of M cost most when
M is small; L is uniform in [1, R].
"""

import random

STEPS = 17
LIMIT = 300000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(2, LIMIT >> step)
    upper = max(1, LIMIT >> step)
    position = min(length - 1, max(1, int((length - 1) ** random_source.random())))
    lower = random_source.randint(1, upper)
    return f"{length} {position} {lower} {upper}\n"
