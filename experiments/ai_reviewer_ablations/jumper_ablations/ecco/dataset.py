"""ECCO's code-editing test split, pinned to one revision of the dataset.

The split is the benchmark: 794 (slow, fast) pairs over 49 problems, the
problems disjoint from the training split's. A revision is pinned because a
dataset on the Hub can change under the same name, and a usecase built from
row 418 has to mean the same pair a year later.
"""

from __future__ import annotations

import dataclasses
import re
import urllib.request
import zipfile
from pathlib import Path

REPOSITORY = "CodeEff/ECCO"
REVISION = "b5689bf5761bc26cfb706c91248d4516175dbbbd"

EDIT_FILE = "edit/test-00000-of-00001-04ddc5c22866ebae.parquet"
STATEMENTS_FILE = "generate/test-00000-of-00001-2e4345c98cdd20fd.parquet"
# ECCO's own runtimes of every user submission, on its own tests. Kept for
# reference: on those tests most programs take as long as the interpreter
# takes to start, which is the reason for scaling the inputs at all.
SPECTRA_FILE = "generate_eval/test-00000-of-00001.parquet"
TESTS_FILE = "test_cases.zip"
FILES = (EDIT_FILE, STATEMENTS_FILE, SPECTRA_FILE, TESTS_FILE)

# public_test_cases: the statement's examples. generated_test_cases: ECCO's
# private tests, from AlphaCode, the ones its correctness is judged on.
# Generated tests break the statement's constraints often enough to matter:
# 50 of p02624's 104 are numbers like "010", on which an accepted
# ``eval(input())`` stops with a SyntaxError.
TEST_KINDS = ("public", "generated")
_TEST = re.compile(
    r"^codenet/(public|generated)_test_cases/(p\d+)/(input|output)\.(\d+)\.txt$"
)


@dataclasses.dataclass(frozen=True)
class Pair:
    """One row of edit/test: the slow program and its fast counterpart."""

    row: int
    problem: str
    slow: str
    fast: str


@dataclasses.dataclass(frozen=True)
class ProblemTest:
    name: str
    input: str
    output: str


def revision_directory(root: Path) -> Path:
    return Path(root) / REVISION


def download(root: Path) -> Path:
    """Every file of the pinned revision into ``root/<revision>``; idempotent."""
    directory = revision_directory(root)
    base = f"https://huggingface.co/datasets/{REPOSITORY}/resolve/{REVISION}"
    for name in FILES:
        path = directory / name
        if path.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{path.name}.partial")
        urllib.request.urlretrieve(f"{base}/{name}", partial)
        partial.replace(path)
    return directory


def _normalised(code: str) -> str:
    return code.replace("\r\n", "\n").replace("\r", "\n")


def _rows(path: Path) -> list[dict]:
    import pyarrow.parquet as parquet

    return parquet.read_table(path).to_pylist()


def load_pairs(directory: Path) -> list[Pair]:
    """Every pair, its row the position the dataset viewer shows it at."""
    return [
        Pair(
            row=row,
            problem=record["problem_id"],
            slow=_normalised(record["input"]),
            fast=_normalised(record["target"]),
        )
        for row, record in enumerate(_rows(Path(directory) / EDIT_FILE))
    ]


def load_statements(directory: Path) -> dict[str, str]:
    return {
        record["problem_id"]: record["problem_description"]
        for record in _rows(Path(directory) / STATEMENTS_FILE)
    }


def problem_tests(
    directory: Path,
    problem: str,
    kinds: tuple[str, ...] = TEST_KINDS,
) -> list[ProblemTest]:
    """The problem's public tests, then ECCO's private ones, of *kinds* only.

    Small - bytes each - and what ECCO decides correctness on. A scaled input
    has no published answer, so on those the fast program's answer is the
    expected one; these are the check that does not depend on it, and the
    only one with many inputs when a usecase runs a single scaled input.
    """
    halves: dict[tuple[str, int], dict[str, str]] = {}
    with zipfile.ZipFile(Path(directory) / TESTS_FILE) as archive:
        for name in archive.namelist():
            match = _TEST.match(name)
            if match is None or match.group(2) != problem or match.group(1) not in kinds:
                continue
            text = archive.read(name).decode("utf-8", errors="replace")
            key = (match.group(1), int(match.group(4)))
            halves.setdefault(key, {})[match.group(3)] = text
    order = {"public": 0, "generated": 1}
    return [
        ProblemTest(
            name=f"{kind}.{number}",
            input=parts["input"],
            output=parts["output"],
        )
        for (kind, number), parts in sorted(
            halves.items(),
            key=lambda item: (order[item[0][0]], item[0][1]),
        )
        if "input" in parts and "output" in parts
    ]
