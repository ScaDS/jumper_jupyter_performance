"""p00468 (JOI 2009 qualifier, Party): how many students are your friends or
friends of your friends, you being student 1.

Input: datasets "n", "m", then m lines "a b"; ended by "0" and "0".
Constraints: at most 5 datasets; 2 <= n <= 500, 1 <= m <= 10000;
1 <= a < b <= n; no friendship is listed twice.

Every step has 5 datasets. Step 0 has n = 500 and m = 10000; each step
divides n by the square root of two and halves m, capped at the pairs there
are. Student 1 gets zero to three friends and every other friendship avoids
it, so the answer ranges from 0 to a large part of the school instead of
always being n - 1.
"""

import random

STEPS = 16
DATASETS = 5
STUDENTS = 500
FRIENDSHIPS = 10000


def _friendships(
    random_source: random.Random,
    students: int,
    count: int,
) -> list[tuple[int, int]]:
    """``count`` distinct pairs a < b among students 2 .. ``students``."""
    pairs_available = (students - 1) * (students - 2) // 2
    if 2 * count > pairs_available:
        every_pair = [
            (first, second)
            for first in range(2, students + 1)
            for second in range(first + 1, students + 1)
        ]
        return random_source.sample(every_pair, count)
    chosen = set()
    while len(chosen) < count:
        first, second = random_source.sample(range(2, students + 1), 2)
        chosen.add((min(first, second), max(first, second)))
    return list(chosen)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    students = max(2, round(STUDENTS / 2 ** (step / 2)))
    count = max(1, min(FRIENDSHIPS >> step, students * (students - 1) // 2))
    lines = []
    for _ in range(DATASETS):
        others_available = (students - 1) * (students - 2) // 2
        own = random_source.randint(
            0,
            min(
                3,
                students - 1,
                count,
            ),
        )
        own = max(own, count - others_available)
        pairs = [(1, friend) for friend in random_source.sample(range(2, students + 1), own)]
        pairs += _friendships(
            random_source,
            students,
            count - own,
        )
        random_source.shuffle(pairs)
        lines.append(str(students))
        lines.append(str(count))
        lines.extend(f"{first} {second}" for first, second in pairs)
    lines.extend(["0", "0"])
    return "\n".join(lines) + "\n"
