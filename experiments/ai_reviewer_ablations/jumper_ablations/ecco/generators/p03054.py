"""p03054 (AGC033 B, LRUD Game): whether the piece stays on the grid when one
player tries to push it off and the other to keep it on.

Input: "H W N", "s_r s_c", S, T.
Constraints: 2 <= H, W <= 2 * 10^5, 2 <= N <= 2 * 10^5, 1 <= s_r <= H,
1 <= s_c <= W; |S| = |T| = N; S and T consist of L, R, U and D.

Step 0 has N at its limit; each step halves N. Even seeds draw H and W from
[2, 2 * 10^5], where the piece mostly survives; odd seeds from [2, 20], where
it mostly falls off, so both answers occur.
"""

import random

STEPS = 17
LIMIT = 200000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    moves = max(2, LIMIT >> step)
    side = LIMIT if seed % 2 == 0 else 20
    height = random_source.randint(2, side)
    width = random_source.randint(2, side)
    row = random_source.randint(1, height)
    column = random_source.randint(1, width)
    first = "".join(random_source.choices("LRUD", k=moves))
    second = "".join(random_source.choices("LRUD", k=moves))
    return f"{height} {width} {moves}\n{row} {column}\n{first}\n{second}\n"
