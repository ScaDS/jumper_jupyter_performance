"""p02573 (ABC177 D, Friends): the size of the largest group of friends.

Input: "N M", then M lines "A B".
Constraints: 2 <= N <= 2 * 10^5, 0 <= M <= 2 * 10^5, 1 <= A, B <= N,
A != B; a fact may be given more than once.

Step 0 has N and M at their limits; each step halves both. Friendships join
persons inside blocks, and the seed sets how many blocks there are - one, ten,
a hundred or a thousand, of random sizes - so the largest group differs from
seed to seed.
"""

import random

STEPS = 17
LIMIT = 200000
BLOCKS = (1, 10, 100, 1000)


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    persons = max(2, LIMIT >> step)
    facts = max(1, LIMIT >> step)
    blocks = max(1, min(BLOCKS[seed % len(BLOCKS)], persons // 2))
    order = list(range(1, persons + 1))
    random_source.shuffle(order)
    # Cut points leave every block at least two persons, so each has a pair.
    cuts = sorted(random_source.sample(range(1, persons // 2), blocks - 1))
    bounds = [0] + [2 * cut for cut in cuts] + [persons]
    members = [order[start:end] for start, end in zip(bounds, bounds[1:])]
    sizes = [len(block) for block in members]
    lines = [f"{persons} {facts}"]
    for block in random_source.choices(
        members,
        weights=sizes,
        k=facts,
    ):
        first, second = random_source.sample(block, 2)
        lines.append(f"{first} {second}")
    return "\n".join(lines) + "\n"
