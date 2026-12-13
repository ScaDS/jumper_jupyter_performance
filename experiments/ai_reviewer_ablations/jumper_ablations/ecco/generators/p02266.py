r"""p02266 (ALDS1_3_D, Areas on the Cross-Section Diagram): the flooded areas
of a terrain drawn with "\", "/" and "_".

Input: one line, the terrain.
Constraints: 1 <= length <= 20000.

Step 0 has the length at its limit; each step divides it by the square root
of two, which halves the work of a solution that rescans the terrain for
every pool. The terrain is a random walk whose slant the seed sets, so the
pools and how many there are differ.
"""

import random

STEPS = 23
LIMIT = 20000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    length = max(1, round(LIMIT / 2 ** (step / 2)))
    down = random_source.uniform(0.3, 0.5)
    flat = random_source.uniform(0.0, 0.2)
    weights = [down, flat, 1.0 - down - flat]
    terrain = random_source.choices(
        "\\_/",
        weights=weights,
        k=length,
    )
    return "".join(terrain) + "\n"
