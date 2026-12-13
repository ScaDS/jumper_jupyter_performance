"""p02824 (AGC041 B, Voting Judges): how many problems can still make the
problemset after M judges each vote for V problems.

Input: "N M V P", then A_1 .. A_N on one line.
Constraints: 2 <= N <= 10^5, 1 <= M <= 10^9, 1 <= V <= N - 1,
1 <= P <= N - 1, 0 <= A_i <= 10^9.

Step 0 has N at its limit; each step halves N. The seed sets the scale that
both the scores and M are drawn from - 10, 1000 or 10^9 - since the answer
turns on how M compares with the gaps between scores.
"""

import random

STEPS = 16
LIMIT = 100000
SCALES = (10, 1000, 10**9)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    problems = max(2, LIMIT >> step)
    scale = SCALES[seed % len(SCALES)]
    judges = random_source.randint(1, scale)
    votes = random_source.randint(1, problems - 1)
    chosen = random_source.randint(1, problems - 1)
    scores = " ".join(str(random_source.randint(0, scale)) for _ in range(problems))
    return f"{problems} {judges} {votes} {chosen}\n{scores}\n"
