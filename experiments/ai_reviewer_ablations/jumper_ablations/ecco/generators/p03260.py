"""p03260 (ABC109 A, ABC333): whether some C in 1 .. 3 makes A * B * C odd.

Input: "A B".
Constraints: 1 <= A, B <= 3.

There are nine inputs in all and a single step; seed k gives the (k mod 9)-th
in order, so neighbouring seeds always differ.
"""

STEPS = 1


def generate_input(seed: int, step: int) -> str:
    first, second = divmod(seed % 9, 3)
    return f"{first + 1} {second + 1}\n"
