"""p02710 (ABC163 F, path pass i): for every colour k, how many simple paths
of a tree visit a vertex of colour k.

Input: N, then c_1 .. c_N on one line, then N - 1 lines "a b".
Constraints: 1 <= N <= 2 * 10^5; 1 <= c_i <= N; the graph is a tree.

Step 0 has N at its limit; each step halves N. The tree is a random recursive
one (every vertex joins an earlier one), relabelled, so it is about 30 deep
rather than a path, which recursive solutions survive. The seed sets how many
colours there are - two, ten, N / 10 or N - so the answers differ.
"""

import random

STEPS = 17
LIMIT = 200000


def generate_input(seed: int, step: int) -> str:
    random_source = random.Random(seed)
    vertices = max(1, LIMIT >> step)
    palette = (2, 10, vertices // 10, vertices)[seed % 4]
    palette = max(1, min(palette, vertices))
    colours = [random_source.randint(1, palette) for _ in range(vertices)]
    label = list(range(1, vertices + 1))
    random_source.shuffle(label)
    edges = []
    for vertex in range(1, vertices):
        parent = random_source.randrange(vertex)
        if random_source.random() < 0.5:
            edges.append(f"{label[vertex]} {label[parent]}")
        else:
            edges.append(f"{label[parent]} {label[vertex]}")
    random_source.shuffle(edges)
    lines = [str(vertices), " ".join(map(str, colours))] + edges
    return "\n".join(lines) + "\n"
