"""One input generator per ECCO problem, written from its statement.

A generator is a module ``p<problem id>.py`` beside this file. Its source is
pasted verbatim into every notebook of its problem, so it is stdlib-only and,
unlike the rest of the package, has no ``from __future__`` import - after
other code in a cell that would be a SyntaxError. It defines:

    STEPS = 16                                  # sizes it offers
    def generate_input(seed, step): -> str     # one input, as stdin text

Step 0 is the largest input the problem's constraints allow; each further
step roughly halves the work a solution has to do. Which parameter that is -
N, a value range, both - is the generator's business, written down in its
docstring. Every input must satisfy every constraint: an accepted submission
is only a reliable judge of an input it was accepted for, and the build
checks the inputs against a sample of them.

Inputs differ by seed, deterministically, and the seeds should not all have
the same answer - a generator whose every input says "Yes" checks nothing.

A problem without a module here has no generator yet; its pairs are left out
under that reason.
"""

from __future__ import annotations

import dataclasses
import hashlib
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent


@dataclasses.dataclass(frozen=True)
class Generator:
    problem: str
    source: str
    steps: int

    @property
    def digest(self) -> str:
        """Names the inputs: a changed generator writes them elsewhere."""
        return hashlib.sha1(self.source.encode("utf-8")).hexdigest()[:12]


def load_generator(problem: str) -> Generator | None:
    path = DIRECTORY / f"{problem}.py"
    if not path.is_file():
        return None
    source = path.read_text(encoding="utf-8")
    namespace = {"__name__": f"generator_{problem}"}
    code = compile(
        source,
        str(path),
        "exec",
    )
    exec(code, namespace)
    if not callable(namespace.get("generate_input")):
        raise ValueError(f"{path} defines no generate_input(seed, step)")
    return Generator(
        problem=problem,
        source=source,
        steps=int(namespace["STEPS"]),
    )


def available_problems() -> list[str]:
    return sorted(path.stem for path in DIRECTORY.glob("p*.py"))
