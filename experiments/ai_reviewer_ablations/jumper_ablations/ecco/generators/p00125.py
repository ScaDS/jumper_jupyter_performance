"""p00125 (AOJ 0125, Number of Days): the days from one date to a later one,
the first counted and the second not, with Gregorian leap years.

Input: datasets "y1 m1 d1 y2 m2 d2", one per line, ended by six -1.
Constraints: at most 50 datasets; date 1 is not later than date 2. The
statement bounds no year. Years here stay in [1600, 2999]: that range crosses
all three leap-year rules (1700, 2000, 2400), and accepted programs tabulate
every day below the year 3000.

Every step has 50 datasets. Step 0 lets the two dates of a dataset lie up to
1400 years apart; each step halves that span, which is what a solution
walking day by day pays for. Spans are drawn per dataset, so answers differ.
"""

import datetime
import random

STEPS = 12
DATASETS = 50
FIRST = datetime.date(
    1600,
    1,
    1,
).toordinal()
LAST = datetime.date(
    2999,
    12,
    31,
).toordinal()


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    span = max(1, (LAST - FIRST) >> step)
    lines = []
    for _ in range(DATASETS):
        length = random_source.randint(0, span)
        start = random_source.randint(FIRST, LAST - length)
        first = datetime.date.fromordinal(start)
        second = datetime.date.fromordinal(start + length)
        lines.append(
            f"{first.year} {first.month} {first.day} "
            f"{second.year} {second.month} {second.day}"
        )
    lines.append("-1 -1 -1 -1 -1 -1")
    return "\n".join(lines) + "\n"
