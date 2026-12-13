"""p02820 (ABC149 D, Prediction and Restriction): the best score at rock,
paper, scissors when the hand of round i - K cannot be played in round i.

Input: "N K", "R S P", then T.
Constraints: 2 <= N <= 10^5, 1 <= K <= N - 1, 1 <= R, S, P <= 10^4;
|T| = N, T consists of r, p and s.

Step 0 has N at its limit; each step halves N. K is drawn from [1, N - 1]
for even seeds and from [1, 10] for odd ones, where the restriction binds
most often.
"""

import random

STEPS = 16
LIMIT = 100000
POINTS_LIMIT = 10**4


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    rounds = max(2, LIMIT >> step)
    widest = rounds - 1 if seed % 2 == 0 else min(rounds - 1, 10)
    restriction = random_source.randint(1, widest)
    points = " ".join(str(random_source.randint(1, POINTS_LIMIT)) for _ in range(3))
    hands = "".join(random_source.choices("rps", k=rounds))
    return f"{rounds} {restriction}\n{points}\n{hands}\n"
