# Run monitor

A read-only web view of an ablation run. It reads files and asks the queue;
it never writes to a run, and it does not import the experiment package.
`PROTOCOL.md` is the contract it relies on.

## Running it

On the cluster, from the experiment root:

```bash
python -m monitor --port 8765
```

It binds to loopback only, so the tunnel from your own machine must end on
the very login node it runs on - not just the same cluster. It prints that
command on start, for example:

```bash
ssh -N -L 8765:localhost:8765 <user>@login2.barnard.hpc.tu-dresden.de
```

then open <http://localhost:8765/>. Rendering happens in your browser; only
JSON crosses the network.

The host in that command is the node's own full name. `--login-host <host>`
replaces it when that name is not the one reachable from outside (an ssh
alias, a jump host).

`--results <dir>` points it elsewhere; the default follows
`JUMPER_ABLATION_STORAGE`, then the experiment's own `results/`.

## What it shows

| Tab | |
|---|---|
| Inputs | Which context sources each preset had, the usecases with their reference facts, and the files the run used |
| Shards | The pass grid, coloured by state or by the job that owns it, and a row per shard with its queue state |
| Results → Tables | Where the output went, a comparison across runs, the metric table, and judge coverage |
| Results → Diagrams | Every verified program of the run between two bounds - one chart per metric, all usecases on each. Pairwise Speedup and Pairwise Memory reduction are drawn between the two humans of the pair; Dataset-wide Speedup and Dataset-wide Memory reduction between the slowest and fastest (most and least memory) accepted CodeNet submission of the problem that answered correctly, each also as "distribution" - the same points over a wave whose width is how many of those submissions run at that speed (a kernel density over the log of the value, as wide at its peak in every usecase), with their median dashed, and once more "horizontal" - the value along x, a row per usecase, the wave standing on the row, the presets and repetitions as lines inside it; Runtime %, Memory % and Share of the human speedup with the pair's two humans as their lines |

The open tab and the run live in the address -
`http://localhost:8765/?run=ecco_paper_pilot#results/diagrams` opens that
run's diagrams directly.

Diagrams are drawn from `verification/`, so a run shows them once
`cli.verify` has been run on it. The toolbar picks the presets (only `base`
by default), all suggestions or each generation's best, and a column per
preset, a column per repetition inside each preset - one repetition is one
review, so a response that failed as a whole is an empty column - or one
pooled column per usecase.

Each chart exports from its mode bar - the camera as PNG (three times the
screen size), the arrow beside it as SVG. The toolbar exports the charts
ticked under "charts", together:

| Export | What it is |
|---|---|
| PNG, SVG | One picture per chart |
| HTML | One file with the data, the page's code and Plotly inside (about 5 MB): the charts with every control of the toolbar, offline, in any browser - for a colleague without the cluster |
| notebook | A Jupyter notebook whose cell outputs hold the figures: interactive in JupyterLab and VS Code, a picture on GitHub; running it draws them again from its own copy, with `plotly` |

All of it is made in the browser - no kaleido needed. Plotly is vendored
under `static/vendor/plotly/` and loaded only when Diagrams is opened; an
exported page takes its code from `static/diagrams/export/`, and the
helpers it shares with the monitor from `static/dom/dom.js`.

Progress comes from the records rather than from the pass index: a pass
writes its verdict only when it ends, which under a full replay is hours
away, so the index cannot say whether anything is happening.

## Why it is a web page and not a desktop one

The cluster's Python has no `_tkinter`, and a desktop toolkit over X11 draws
on the login node and ships pixels over the network. A page renders on your
machine and needs nothing installed there.
