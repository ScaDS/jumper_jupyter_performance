"""p02411 (ITP1_7_A, Grading): a grade per student from three scores.

Input: lines "m f r", ended by "-1 -1 -1".
Constraints: at most 50 students; m and f are -1 or 0 .. 50, r is -1 or
0 .. 100.

The work per student is constant, so there is little to scale: step 0 has
50 students and each step halves them. A score is missing (-1) one time in
ten and uniform otherwise, so every grade occurs; no student has all three
missing, which would end the input.
"""

import random

STEPS = 5
STUDENTS = 50


def _score(random_source: random.Random, limit: int) -> int:
    return -1 if random_source.random() < 0.1 else random_source.randint(0, limit)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    lines = []
    while len(lines) < max(1, STUDENTS >> step):
        scores = (_score(random_source, 50), _score(random_source, 50), _score(random_source, 100))
        if scores != (-1, -1, -1):
            lines.append(" ".join(map(str, scores)))
    lines.append("-1 -1 -1")
    return "\n".join(lines) + "\n"
