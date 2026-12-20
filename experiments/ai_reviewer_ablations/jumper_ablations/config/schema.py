"""Typed view over the Hydra-composed config.

Hydra composes and records; these models are what the rest of the harness
actually reads, so a typo in a YAML file fails at startup with a field name
rather than four minutes into a benchmark with an AttributeError.
"""

from __future__ import annotations

from typing import ClassVar, Literal

from omegaconf import DictConfig, OmegaConf
from pydantic import BaseModel, Field, model_validator

CONTEXT_FAMILY = "context"
PROMPT_FAMILY = "prompt"


class AblationEffect(BaseModel):
    """What a preset switches, in the reviewer's own two buckets.

    ``context`` toggles ids the collector knows (data really disappears);
    ``overrides`` toggles prompt items (the wording changes, the data does
    not). They are merged into one flat map downstream, exactly as the
    reviewer's own strategy loader does it.
    """

    context: dict[str, bool] = Field(default_factory=dict)
    overrides: dict[str, bool] = Field(default_factory=dict)


class AblationConfig(BaseModel):
    """One ablation, which is also literally one reviewer strategy."""

    id: str
    name: str
    description: str = ""
    family: Literal["context", "prompt"] = CONTEXT_FAMILY
    require_note: bool = False
    note: str = ""
    effect: AblationEffect = Field(default_factory=AblationEffect)

    def flat_overrides(self) -> dict[str, bool]:
        """The ``id -> enabled`` map the reviewer applies.

        Prompt overrides win on a collision, matching
        ``strategy/loader.py`` - the two buckets share an id namespace on
        purpose, so one toggle can drop both a payload and the sentence
        promising it.
        """
        return {**self.effect.context, **self.effect.overrides}


class SuiteConfig(BaseModel):
    """The grid: which usecases, crossed with which ablations.

    This is the declarative half of a run. Everything below it says how hard
    each cell of the grid is hit, not which cells exist.
    """

    id: str
    description: str = ""
    usecases: list[str]
    ablations: list[str]


class BenchmarkProtocol(BaseModel):
    """How the suggestions get measured.

    ``mode`` decides which of the two shapes of the command runs. With
    ``separate`` the review is asked for on its own and the benchmark follows
    as ``--resume <id> --benchmark``, which is how the two commands are meant
    to be used together: look at the options, then spend the machine time. It
    also records the suggestions as the model wrote them, before the repair
    loop overwrites them, which is the only way to see what a repair changed.
    With ``inline`` the notebook's own ``--benchmark`` review runs as written.
    """

    enabled: bool = True
    mode: Literal["separate", "inline"] = "separate"
    # The reviewer's median drops the first run, so one measured repetition
    # needs two.
    runs: int = Field(default=7, ge=2)
    fix_attempts: int = Field(default=3, ge=0)
    # A variant is killed past this multiple of the original's duration. The
    # magic has no flag for it, so the harness sets it in the kernel; None
    # keeps the extension's own default.
    timeout_factor: float | None = Field(default=None, gt=0)
    # Keep every replay's perf samples of the timed cell, written beside the
    # records as perf_series/<record id>.json.gz. The reviewer drops them by
    # default; an experiment keeps them, since getting them later costs a sweep.
    keep_perf_series: bool = True
    extra_replay_modes: list[str] = Field(default_factory=list)


class SamplingProtocol(BaseModel):
    """What the reviewer's model is allowed to vary between generations.

    Left to the server, sampling is undefined: the shipped config has
    ``temperature`` and ``seed`` unset, so ten "independent generations" are
    ten draws from whatever the endpoint defaulted to that day, and the spread
    between them is not a property of the experiment.

    Pinning the temperature fixes how much the model is allowed to wander.
    ``seed_base`` then makes the wandering reproducible *and* paired: every
    preset's generation N is asked for under seed ``seed_base + N``, so two
    presets at the same generation differ in the context and in nothing else.
    That pairing is what the report's paired delta rests on.

    ``seed_base: null`` leaves the seed unset, which is the right choice only
    if the endpoint ignores it.
    """

    temperature: float | None = 0.7
    top_p: float | None = None
    seed_base: int | None = 1000

    # Room for every generation of one repetition before the next repetition
    # starts. Seeding on the generation alone gave repetition 1 the same
    # seeds as repetition 0, so the repetitions that exist to measure spread
    # were asked to redraw the same samples.
    REPETITION_STRIDE: ClassVar[int] = 1000

    def seed_for(self, generation: int, repetition: int = 0) -> int | None:
        if self.seed_base is None:
            return None
        return (
            self.seed_base + repetition * self.REPETITION_STRIDE + generation
        )

    def as_applied(self, generation: int, repetition: int = 0) -> dict:
        return {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "seed": self.seed_for(generation, repetition),
        }


class KernelProtocol(BaseModel):
    name: str = "python3"
    startup_timeout: int = 180
    cell_timeout: int = 14400


class ProtocolConfig(BaseModel):
    generations_per_target: int = Field(default=10, ge=1)
    repetitions: int = Field(default=1, ge=1)
    pin_target_cell: bool = True
    # The benchmark exports a session archive per measurement and never
    # removes it. Nothing downstream reads them - the verdicts and timings
    # are already in the record - and they are the largest thing a sweep
    # produces by two orders of magnitude, so they go once the pass that
    # made them is finished. Set this to keep them for debugging, and watch
    # the disk.
    keep_benchmark_workdirs: bool = False
    level: str = "process"
    # Options each review asks for (``ai.suggestions.count``), set in the
    # kernel before the first review. None keeps the extension's default, so
    # a protocol that does not say runs whatever the installed JUmPER ships.
    suggestion_count: int | None = Field(default=None, ge=1)
    # Fields of the extension's ``ai.llm`` to replace in the kernel before the
    # first review (model, enable_thinking, extra_body, ...). Empty keeps the
    # installed JUmPER's own. Sampling is not set here but in ``sampling``,
    # which pins it per generation.
    llm: dict = Field(default_factory=dict)
    # Hide every GPU from the monitor (JUMPER_HIDE_GPUS in the kernel's
    # environment, inherited by its benchmark replays), so the reviewer sees a
    # CPU-only machine on a node whose GPUs the job holds only to be admitted.
    hide_gpus: bool = False
    benchmark: BenchmarkProtocol = Field(default_factory=BenchmarkProtocol)
    sampling: SamplingProtocol = Field(default_factory=SamplingProtocol)
    kernel: KernelProtocol = Field(default_factory=KernelProtocol)


class MetricItem(BaseModel):
    """The on/off switch for one metric, plus whatever it needs to know."""

    id: str
    enabled: bool = True
    parameters: dict = Field(default_factory=dict)


class MetricGroupConfig(BaseModel):
    metrics: list[MetricItem] = Field(default_factory=list)

    def enabled_ids(self) -> list[str]:
        return [item.id for item in self.metrics if item.enabled]

    def parameters_for(self, metric_id: str) -> dict:
        for item in self.metrics:
            if item.id == metric_id:
                return dict(item.parameters)
        return {}


class MetricsConfig(BaseModel):
    """The two categories, kept apart because they answer different questions.

    Both are read through the same registry and scored through the same
    evaluation methods; only the lists are separate.
    """

    analysis: MetricGroupConfig = Field(default_factory=MetricGroupConfig)
    suggestions: MetricGroupConfig = Field(default_factory=MetricGroupConfig)


class JudgeConfig(BaseModel):
    blind: bool = True
    sample_per_cell: int | None = None
    sources: list[str] = Field(default_factory=list)


class BootstrapConfig(BaseModel):
    # A resample count of zero yields no interval, and a confidence outside
    # (0, 1) indexes a percentile that does not exist - both silently, in
    # the middle of a sweep that has already been paid for.
    samples: int = Field(default=10000, ge=100)
    confidence: float = Field(default=0.95, gt=0.0, lt=1.0)
    seed: int = 0


class ReportingConfig(BaseModel):
    baseline_ablation: str = "base"
    bootstrap: BootstrapConfig = Field(default_factory=BootstrapConfig)
    figures: bool = True
    # Usecases are summarised independently, so they parallelise exactly.
    # 0 means choose, and the choice stays modest because the report is
    # usually run on a login node that other people are using. The result
    # does not depend on this: every resample is drawn from a seed fixed by
    # the unit set, not by the order work happens to complete in.
    workers: int = Field(default=0, ge=0)


class ShardConfig(BaseModel):
    """Which slice of the pass grid this invocation executes.

    A run is a grid of independent kernel passes, so the obvious way to spend
    a cluster is one pass per node. Sharding says which passes belong to this
    job; the experiment's definition - suite, protocol, usecases, ablations -
    stays identical in every job, which is what lets them share one run
    directory and one report.

    This is deliberately not part of the protocol. The protocol is compared
    when a run is resumed, and shards must not look to each other like
    different experiments.
    """

    index: int = Field(default=0, ge=0)
    count: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _index_is_within_count(self) -> "ShardConfig":
        if self.index >= self.count:
            raise ValueError(
                f"shard {self.index} of {self.count} does not exist"
            )
        return self

    def slice_of(self, items: list) -> list:
        """This shard's share, taken by striding rather than by blocks.

        Passes differ in cost - a preset that returns fewer suggestions
        benchmarks faster - so contiguous blocks would leave one job running
        long after the others finished. Striding interleaves them.
        """
        return items[self.index :: self.count]

    @property
    def label(self) -> str:
        return f"{self.index:02d}-of-{self.count:02d}"


class ExperimentConfig(BaseModel):
    """Everything one run of the experiment was told to do."""

    run_id: str
    # The filesystem the run writes to; results_root and workspace_root are
    # derived from it in the yaml.
    storage_root: str = ""
    results_root: str
    workspace_root: str
    usecases_root: str
    target_run: str | None = None
    suite: SuiteConfig
    protocol: ProtocolConfig
    judge: JudgeConfig
    metrics: MetricsConfig
    reporting: ReportingConfig
    shard: ShardConfig = Field(default_factory=ShardConfig)
    # Which recorded passes a resume skips: "ok" retries every failure,
    # "recorded" runs only the passes that have no outcome at all.
    resume_skip: Literal["ok", "recorded"] = "ok"
    # cli.verify on generated ECCO usecases: whether to time the CodeNet
    # submissions (Runtime % / Memory %). Off, it measures correctness and
    # the references only - hours instead of a day or two.
    verify_population: bool = True
    # cli.verify: only these usecase ids; empty verifies every one of the run.
    verify_usecases: list[str] = Field(default_factory=list)


def load_experiment_config(config: DictConfig) -> ExperimentConfig:
    """Validate the Hydra-composed config into :class:`ExperimentConfig`."""
    raw = OmegaConf.to_container(config, resolve=True)
    return ExperimentConfig.model_validate(raw)


def load_ablation_config(config: DictConfig) -> AblationConfig:
    """Validate one composed ``configs/ablation/<id>.yaml`` entry."""
    raw = OmegaConf.to_container(config, resolve=True)
    return AblationConfig.model_validate(raw)
