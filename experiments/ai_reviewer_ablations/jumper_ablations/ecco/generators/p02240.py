"""p02240 (ALDS1_11_D, Connected Components): for each query, whether two
users are connected.

Input: "n m", m lines "s t", then q, then q lines "s t"; users are 0 .. n-1.
Constraints: 2 <= n <= 100000, 0 <= m <= 100000, 1 <= q <= 10000.

Step 0 has n = m = 100000 and q = 10000; each step divides all three by the
square root of two, which halves the work of a search per query. With as many
distinct relations as users, the graph has one large component and many
small ones, so queries between random users answer both "yes" and "no".
"""

import random

STEPS = 30
USERS = 100000
QUERIES = 10000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    scale = 2 ** (step / 2)
    users = max(2, round(USERS / scale))
    queries = max(1, round(QUERIES / scale))
    count = min(users, users * (users - 1) // 2)
    relations = set()
    while len(relations) < count:
        first, second = random_source.sample(range(users), 2)
        relations.add((min(first, second), max(first, second)))
    relations = list(relations)
    random_source.shuffle(relations)
    lines = [f"{users} {count}"]
    lines.extend(f"{first} {second}" for first, second in relations)
    lines.append(str(queries))
    lines.extend(
        f"{random_source.randrange(users)} {random_source.randrange(users)}"
        for _ in range(queries)
    )
    return "\n".join(lines) + "\n"
