"""Discovering usecases, so adding one is dropping a notebook in.

A usecase is a notebook under ``usecases/``. Its id is its path without the
extension - ``minian/cell_40``, ``robotics/vae_model_training`` - so the
directory tree is the naming scheme and nothing has to be registered.

The manifest beside it is **optional**. Without one the harness still runs the
notebook: the title and payload type come from the notebook's own header, and
the benchmark falls back to the protocol's defaults. What a manifest adds is
the thing a notebook genuinely cannot state - the reference facts a correct
analysis is measured against - plus per-usecase benchmark overrides. A usecase
with no facts is measurable on its suggestions and abstains on evidence
coverage, which is the honest outcome rather than a zero.
"""

from __future__ import annotations

import dataclasses
import os
from typing import Literal
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from jumper_ablations.paths import USECASES_DIR
from jumper_ablations.usecases.notebook import (
    NotebookLayout,
    payload_type_of,
    read_layout,
    read_notebook,
    title_of,
)

NOTEBOOK_SUFFIX = ".ipynb"
MANIFEST_SUFFIX = ".yaml"

# Checkpoints, exports and the like: anything under a dot directory or an
# ipynb checkpoint folder is not a usecase.
_IGNORED_PARTS = (".ipynb_checkpoints",)


# The seven ids the reviewer's collector actually gates. A fact attributed to
# anything else is unreachable by construction: it can never be in the
# enabled set, so conditional coverage would count it as lost from every
# preset including the full-context one.
SourceId = Literal[
    "code",
    "timing",
    "tags",
    "perf",
    "raw_perf",
    "hardware",
    "packages",
]


class ReferenceFact(BaseModel):
    """One fact a correct analysis is expected to contain.

    ``source`` names the single context source the fact can be read from,
    which is what makes conditional coverage - recall over the facts this
    ablation could still reach - a different number from global coverage.
    """

    id: str
    source: SourceId
    fact: str
    # A weightless fact contributes nothing to either coverage number, which
    # is a way of writing a fact down and not measuring it.
    weight: float = Field(default=1.0, gt=0.0)
    tolerance: float | None = None


class UsecaseWorkspace(BaseModel):
    """Whether passes of this usecase may share a working directory.

    ``shared`` is the default and the reason the directory is per family
    rather than per pass: minian/cell_77 reads the store minian/cell_40's
    pipeline wrote, and separate directories would mean recomputing it.

    ``per_pass`` is for a usecase that *writes* where it works. Payloads do:
    minian's update_temporal saves its intermediates back into the store it
    read from, so two passes running at once collide on a directory one of
    them has not finished replacing. A usecase that writes cannot be run
    concurrently out of one directory, and the experiment exists to run
    presets concurrently.

    ``seed`` maps a directory to the entries to link into the private copy
    of it. The directory is created for real and each named entry becomes a
    symlink, so reads resolve to the one copy on disk and writes land beside
    the links. Copying a multi-gigabyte store per pass would work too, and
    would cost an hour a run to say the same thing.

    Name only what the payload **reads**. A linked entry that it overwrites
    is worse than an absent one: minian saves with ``overwrite=True``, which
    removes the old group first, and removing a symbolic link that way
    fails. Everything the payload writes should simply not be there.
    """

    mode: Literal["shared", "per_pass"] = "shared"
    seed: dict[str, list[str]] = Field(default_factory=dict)


class UsecaseBenchmark(BaseModel):
    replay_mode: str = "full"
    extra_replay_modes: list[str] = Field(default_factory=list)
    # Top-level names of the payload cell that hold its result, passed to the
    # reviewer as ``--result-names``. Declared here because only the payload
    # knows: the reviewer compares whatever the cell happens to bind, and on a
    # cell whose output is a list that came down to whichever scalar survived.
    # Empty leaves the reviewer comparing every binding, as before.
    result_names: list[str] = Field(default_factory=list)


class UsecaseVerification(BaseModel):
    """How cli.verify re-measures this usecase the way its source paper did.

    ``kernelbench`` times the suggested ``Model`` per call and checks it with
    ``allclose`` on fresh random inputs, against the original Model in eager
    mode and under ``torch.compile``. ``ecco`` runs every program in a fresh
    process over the notebook's scaled inputs, against the human fast
    solution and the population of CodeNet submissions. Paths are relative to
    the directory the manifest sits in.
    """

    kind: Literal["kernelbench", "ecco"]
    timeout_s: float = Field(default=600.0, gt=0.0)
    # kernelbench: timed calls per model, and inputs the outputs are compared on.
    trials: int = Field(default=100, gt=0)
    warmup: int = Field(default=3, ge=0)
    correctness_trials: int = Field(default=5, gt=0)
    atol: float = 1e-2
    rtol: float = 1e-2
    # ecco: the human fast solution, and the CodeNet submissions to rank against.
    reference_solution: str = ""
    submissions: str = ""
    parallel_submissions: int = Field(default=8, gt=0)
    # ecco, generated by cli.build_ecco: the generator step and the number of
    # inputs the payload runs. Set, cli.verify measures every program on input
    # files written once per run instead of in the prefix, and ranks against
    # one population per problem and step. ``calibration`` is what the build
    # measured, ``input_checksum`` among it.
    inputs_step: int | None = Field(default=None, ge=0)
    inputs_count: int | None = Field(default=None, gt=0)
    calibration: dict = Field(default_factory=dict)
    # ecco, generated: ECCO's own tests, input_<n>.txt / output_<n>.txt. A
    # suggestion is correct when it also prints their outputs, which is
    # ECCO's criterion and the one check a single scaled input cannot make.
    tests: str = ""


class UsecaseManifest(BaseModel):
    """Everything about a usecase that the notebook cannot state itself."""

    id: str
    title: str = ""
    payload_type: str = ""
    description: str = ""
    preconditions: list[str] = Field(default_factory=list)
    # Environment the notebook needs, exported into the kernel and inherited
    # by the benchmark's replay children. This is how a usecase pins an
    # absolute path to data it reads: a replay runs in a fresh temporary
    # directory, so anything the notebook resolves relative to the working
    # directory is simply not there when it is measured.
    #
    # ${workspace} expands to the directory the notebook is executed in.
    environment: dict = Field(default_factory=dict)
    benchmark: UsecaseBenchmark = Field(default_factory=UsecaseBenchmark)
    workspace: UsecaseWorkspace = Field(default_factory=UsecaseWorkspace)
    reference_facts: list[ReferenceFact] = Field(default_factory=list)
    # Where the payload was taken from, as links a reader can open.
    dataset: dict = Field(default_factory=dict)
    verification: UsecaseVerification | None = None

    @model_validator(mode="after")
    def _fact_ids_are_unique(self) -> "UsecaseManifest":
        # Coverage is a weighted recall keyed by fact id. A repeated id makes
        # one fact shadow another: the denominator counts both, the numerator
        # can only ever credit one.
        seen = set()
        for fact in self.reference_facts:
            if fact.id in seen:
                raise ValueError(f"duplicate reference fact id {fact.id!r}")
            seen.add(fact.id)
        return self

    def facts_by_source(self) -> dict[str, list[ReferenceFact]]:
        grouped: dict[str, list[ReferenceFact]] = {}
        for fact in self.reference_facts:
            grouped.setdefault(fact.source, []).append(fact)
        return grouped

    def total_weight(self) -> float:
        return sum(fact.weight for fact in self.reference_facts)

    def resolved_environment(self, workspace: Path) -> dict:
        """The declared environment with ${workspace} filled in."""
        return {
            name: str(value).replace("${workspace}", str(workspace))
            for name, value in self.environment.items()
        }


@dataclasses.dataclass(frozen=True)
class Usecase:
    """A notebook, where the target sits inside it, and what it is about."""

    manifest: UsecaseManifest
    # Absent on a usecase rebuilt from a run snapshot: scoring needs the
    # manifest and never the notebook, and a run must stay scoreable after
    # its notebook has been edited, moved or deleted.
    notebook_path: Path | None = None
    layout: NotebookLayout | None = None
    manifest_path: Path | None = None

    @classmethod
    def from_snapshot(cls, manifest: dict) -> "Usecase":
        """A usecase as a finished run recorded it."""
        return cls(manifest=UsecaseManifest.model_validate(manifest))

    @property
    def id(self) -> str:
        return self.manifest.id

    @property
    def directory(self) -> Path:
        return self.notebook_path.parent

    @property
    def slug(self) -> str:
        """The id as one filesystem- and column-safe token."""
        return self.manifest.id.replace("/", "-")

    @property
    def has_reference_facts(self) -> bool:
        return bool(self.manifest.reference_facts)


def _identifier(notebook_path: Path, root: Path) -> str:
    return notebook_path.relative_to(root).with_suffix("").as_posix()


def _load(notebook_path: Path, root: Path) -> Usecase:
    identifier = _identifier(notebook_path, root)
    manifest_path = notebook_path.with_suffix(MANIFEST_SUFFIX)
    notebook = read_notebook(notebook_path)

    data = {}
    if manifest_path.is_file():
        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        declared = data.get("id")
        if declared and declared != identifier:
            raise ValueError(
                f"{manifest_path} declares id '{declared}' but sits at "
                f"'{identifier}'; the path is the id"
            )

    data.setdefault("id", identifier)
    data.setdefault("title", title_of(notebook) or notebook_path.stem)
    data.setdefault("payload_type", payload_type_of(notebook))

    return Usecase(
        manifest=UsecaseManifest.model_validate(data),
        notebook_path=notebook_path,
        layout=read_layout(notebook_path),
        manifest_path=manifest_path if manifest_path.is_file() else None,
    )


def _is_candidate(path: Path) -> bool:
    return not any(
        part.startswith(".") or part in _IGNORED_PARTS for part in path.parts
    )


def notebook_paths(root: Path) -> list[Path]:
    """Every notebook under *root*, through symbolic links to directories.

    A generated family is too large for the repository and lives on the
    project filesystem behind a link, as results/ and workspace/ do, and
    ``rglob`` does not follow one.
    """
    found = []
    for directory, _subdirectories, files in os.walk(root, followlinks=True):
        found.extend(
            Path(directory) / name for name in files if name.endswith(NOTEBOOK_SUFFIX)
        )
    return sorted(found)


def discover_usecases(root: Path = USECASES_DIR) -> dict[str, Usecase]:
    """Every usecase notebook under *root*, keyed by id, in path order."""
    root = Path(root)
    usecases = {}
    for notebook_path in notebook_paths(root):
        if not _is_candidate(notebook_path.relative_to(root)):
            continue
        usecase = _load(notebook_path, root)
        usecases[usecase.id] = usecase
    return usecases


def get_usecase(usecase_id: str, root: Path = USECASES_DIR) -> Usecase:
    """One usecase by id; a wrong id lists the ones that exist."""
    root = Path(root)
    notebook_path = root / f"{usecase_id}{NOTEBOOK_SUFFIX}"
    if notebook_path.is_file():
        return _load(notebook_path, root)
    available = ", ".join(discover_usecases(root)) or "none"
    raise KeyError(f"unknown usecase '{usecase_id}'; available: {available}")
