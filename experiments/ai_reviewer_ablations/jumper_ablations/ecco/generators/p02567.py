"""p02567 (AtCoder Library Practice Contest J, Segment Tree): point updates,
range maxima, and the first index from X on whose value reaches V.

Input: "N Q", A_1 .. A_N on one line, then Q queries "T X V" or "T L R".
Constraints: 1 <= N, Q <= 2 * 10^5; 0 <= A_i, V_i <= 10^9; 1 <= X_i <= N;
1 <= L_i <= R_i <= N; T_i is 1, 2 or 3.

Step 0 has N and Q at their limits; each step halves both. The three query
types are equally likely. Half of the type-3 thresholds are values already
in the array and half are uniform, so the answers include indices and N + 1.
"""

import random

STEPS = 17
LIMIT = 200000
VALUE_LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, LIMIT >> step)
    queries = max(1, LIMIT >> step)
    values = [random_source.randint(0, VALUE_LIMIT) for _ in range(length)]
    lines = [f"{length} {queries}", " ".join(map(str, values))]
    for _ in range(queries):
        kind = random_source.randint(1, 3)
        if kind == 1:
            lines.append(f"1 {random_source.randint(1, length)} {random_source.randint(0, VALUE_LIMIT)}")
        elif kind == 2:
            left = random_source.randint(1, length)
            right = random_source.randint(1, length)
            lines.append(f"2 {min(left, right)} {max(left, right)}")
        else:
            if random_source.random() < 0.5:
                threshold = random_source.choice(values)
            else:
                threshold = random_source.randint(0, VALUE_LIMIT)
            lines.append(f"3 {random_source.randint(1, length)} {threshold}")
    return "\n".join(lines) + "\n"
