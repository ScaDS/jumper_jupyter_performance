# noJUmP — Performance Monitoring Demo (Pure Python)

This demo shows how to use JUmPER's performance monitoring from a **plain
Python script** — no Jupyter notebook required.  It replicates the workload
from `demos/metric_demo.ipynb` but uses the context-manager API
(`service.monitored()`) to delimit "cells" (code segments) so that each
phase of the workload is tracked separately.

Two variants are provided:

- **Single-node** (`run_demo.py`) — runs on one node, uses the default
  monitor backend.
- **Multi-node** (`run_demo_multinode.py`) — runs across multiple
  SLURM-allocated nodes, uses the `slurm_multinode` monitor backend.

## Quick smoke test (Python only)

`run_demo_simple.py` is a minimal check that only needs Python — no
PyTorch, CUDA or environment modules.  It runs ~40 s of sleeps, CPU burn
and a 500 MB allocation, then exports to `run_simple_YYYYMMDD_HHMMSS_job<ID>/`
(the `_job<ID>` suffix is added when running under SLURM).

```bash
git clone https://github.com/ScaDS/jumper_jupyter_performance.git
python -m venv venv
source venv/bin/activate
pip install ./jumper_jupyter_performance
pip install nvidia-ml-py           # NVIDIA GPU metrics
cd jumper_jupyter_performance/demos/noJUmP

python run_demo_simple.py          # directly, or:
sbatch run_demo_simple.sbatch      # via SLURM (submit with the venv active)

sbatch run_demo_multinode_simple.sbatch   # multi-node variant (2 nodes)
```

The multi-node variant runs sleep / CPU burn / 500 MB on each node in turn,
then a CPU burn on all nodes at once, and exports to
`run_multinode_simple_YYYYMMDD_HHMMSS_job<ID>/`.

## Prerequisites

- Python ≥ 3.8
- A virtual environment (recommended)
- The `jumper-extension` package installed (see below)

## 1. Create a virtual environment and install JUmPER

```bash
# From the project root (the folder containing pyproject.toml)
python -m venv venv
source venv/bin/activate

# Install the extension in editable mode
pip install -e .

# For GPU monitoring (optional, NVIDIA only):
pip install nvidia-ml-py
```

## 2. Run the demo interactively

From this directory (`demos/noJUmP`):

```bash
python run_demo.py
```

The script runs several workload phases (CPU-bound Pi computation, memory
allocation, disk I/O, and optional CUDA operations) while monitoring
performance.  Each phase is wrapped in a `service.monitored()` context
manager so it appears as a separate "cell" in the performance data.

### Export level

The export level is chosen automatically based on the environment:

- **Running directly** (no SLURM): exports use the `user` level.
- **Running inside a SLURM allocation** (`SLURM_JOB_ID` set): exports use the `slurm` level.

All export formats (JPEG, pickle, CSV) use the same level, and the level
is included in the filenames.

### Output files

Each run creates a timestamped subdirectory `run_YYYYMMDD_HHMMSS[_job<ID>]/`
(`_job<ID>` is appended under SLURM so concurrent jobs never share an
output directory) containing all exported data (shown with `user` level;
replace with `slurm` when running under SLURM):

| File | Description |
|---|---|
| `perf_plot_user.jpeg` | Static performance plot (JPEG) |
| `perf_data_user.pkl` | Pickle file with raw performance DataFrames |
| `perf_data_user.csv` | Performance data as CSV (user level) |
| `session/` | Full JUmPER session directory (CSVs, cell history, manifest) |

## 3. Run via SLURM (HPC)

An sbatch script is provided for submitting the demo to a SLURM cluster.

```bash
# Edit run_demo.sbatch to set your venv path or module loads, then:
sbatch run_demo.sbatch
```

Before submitting, adjust the environment activation in
`run_demo.sbatch`:

- Set `VENV_PATH` to your virtual environment, or
- Adjust the `module load` line to match your HPC environment.

The sbatch script requests 1 node, 8 CPUs, 8 GB RAM, and 15 minutes wall
time.  Adjust these in the `#SBATCH` directives as needed.  Uncomment the
`--gres=gpu:1` line if you want GPU monitoring.

SLURM output (stdout/stderr) is written to `nojump_demo_<jobid>.out` /
`.err`.

## 4. Run the multi-node demo via SLURM (HPC)

A second sbatch script is provided for running the demo across **multiple
nodes** in a SLURM allocation.  This uses the `slurm_multinode` monitor
backend, which launches a collector on every allocated node via `srun` and
aggregates their samples.  The workload is executed sequentially on each
node (node 1 first, then node 2, etc.).

```bash
# Edit run_demo_multinode.sbatch to set your venv path or module loads, then:
sbatch run_demo_multinode.sbatch
```

The sbatch script requests 2 nodes by default.  Adjust the `#SBATCH`
directives as needed (e.g. `--nodes=4` for more nodes).

Each run creates a timestamped subdirectory
`run_multinode_YYYYMMDD_HHMMSS_job<ID>/` containing:

| File | Description |
|---|---|
| `perf_plot_slurm.jpeg` | Static performance plot (JPEG) |
| `perf_data_slurm.pkl` | Pickle file with raw performance DataFrames |
| `perf_data_slurm.csv` | Performance data as CSV (slurm level) |
| `session/` | Full JUmPER session directory (CSVs, cell history, manifest) |

SLURM output (stdout/stderr) is written to `nojump_multinode_<jobid>.out` /
`.err`.

## 5. Analyzing the results

An analysis notebook is provided in `analyze_results.ipynb`.

The notebook automatically finds the latest `run_YYYYMMDD_HHMMSS[_job<ID>]/`
or `run_multinode_YYYYMMDD_HHMMSS[_job<ID>]/` subdirectory.  It shows three ways to load
and inspect the exported data:

1. **Session import** — `%import_session` via the JUmPER extension,
   giving full interactive plots and reports.
2. **Pickle file** — load `perf_data_<level>.pkl` directly with `pickle`
   or `pandas`.
3. **CSV files** — read the per-level CSVs in the `session/` directory
   directly.

Open the notebook in JupyterLab (or VS Code) on your local machine or
any environment with JUmPER installed:

```bash
jupyter lab analyze_results.ipynb
```

No execution of the notebook is required — it is provided as a reference
for how to load and explore the data.
