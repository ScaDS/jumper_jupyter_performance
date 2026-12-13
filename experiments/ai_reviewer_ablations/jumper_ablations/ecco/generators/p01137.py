"""p01137 (ICPC Japan Domestic 2008 B, Space Coconut Crab): for an energy e,
the least x + y + z over non-negative integers with x + y^2 + z^3 = e.

Input: datasets, one positive integer e per line, ended by a line "0".
Constraints: e <= 10^6. ECCO's copy of the statement stops before its input
section; this is the original's, and ECCO's tests have the same shape. How
many datasets an input has is this generator's choice: 1000 at most. ECCO's
tests have six; with a hundred a slow program spends a few milliseconds per
input, too little to reach the calibration window in 200 inputs.

Step 0 has 1000 datasets, each e drawn from the upper half of its range; each
step halves the number of datasets. Every e is drawn on its own, so answers
differ.
"""

import random

STEPS = 10
DATASETS = 1000
LIMIT = 10**6


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    count = max(1, DATASETS >> step)
    energies = [random_source.randint(LIMIT // 2, LIMIT) for _ in range(count)]
    return "\n".join(map(str, energies)) + "\n0\n"
