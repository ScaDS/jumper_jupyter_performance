"""p02996 (ABC131 D, Megalomania): can N jobs all meet their deadlines?

Input: N, then N lines "A_i B_i" - job i takes A_i units and is due at B_i.
Constraints: 1 <= N <= 2 * 10^5, 1 <= A_i, B_i <= 10^9, all integers.

Step 0 has N at its limit and deadlines reaching 9.9 * 10^8; each step up to
HORIZON_STEPS - 1 halves the deadline horizon, which is what a solution
walking every time unit pays for. The steps after it halve N instead, for
solutions quadratic in N (a bubble sort, a min() per job), which no horizon
brings under 20 s while N stays at its limit; up to HORIZON_STEPS - 1 the
inputs are what they were before those steps were added. Even seeds are
schedulable in the order generated; odd seeds get one job that cannot meet
its deadline (A = 2, B = 1), so both answers occur.
"""

import random

STEPS = 26
HORIZON_STEPS = 16
JOBS = 200000
LIMIT = 10**9


def generate_input(seed: int, step: int) -> str:
    rng = random.Random(seed)
    horizon = (LIMIT * 9 // 10) >> min(step, HORIZON_STEPS - 1)
    jobs = JOBS >> max(0, step - (HORIZON_STEPS - 1))
    mean = max(1, horizon // jobs)
    durations = [rng.randint(1, 2 * mean) for _ in range(jobs)]
    deadlines = []
    total = 0
    for duration in durations:
        total += duration
        deadlines.append(min(LIMIT, total + rng.randint(0, horizon // 10)))
    if seed % 2:
        late = rng.randrange(jobs)
        durations[late] = 2
        deadlines[late] = 1
    pairs = list(zip(durations, deadlines))
    rng.shuffle(pairs)
    return f"{jobs}\n" + "\n".join(f"{duration} {deadline}" for duration, deadline in pairs) + "\n"
