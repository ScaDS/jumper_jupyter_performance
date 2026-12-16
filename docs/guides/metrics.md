# Metrics Reference

JUmPER samples metrics per aggregation **level**: `process` (the monitored
process and its children), `user` (all your processes on the node),
`slurm` (the job's processes on the node) and `system` (the whole node).

In interactive plots each metric shows a *scope hint* under its title that
states what the counter actually covers — pay attention to it before
interpreting numbers.

---

## CPU

| Key | Column | Scope |
|-----|--------|-------|
| `cpu_all`, `cpu` | `cpu_util_*` | `process`/`user`/`slurm`: sum of per-process `cpu_percent()` **divided by allocated CPUs** (`sched_getaffinity`); `system`: per-core percent of all node cores |

!!! warning "SLURM CPU binding"
    Without `--cpus-per-task`, SLURM pins each task to **one** core
    (`cpus-per-task=1` default). JUmPER's `num_cpus` then reports the
    affinity size, not the node size — an *exclusive* node does not imply
    all cores are allocated. Request cores explicitly, e.g.
    `--cpus-per-task=127`.

## Memory

| Key | Column | Scope |
|-----|--------|-------|
| `memory`, `mem_*` | `memory`, `memory_percent` | level-scoped RSS; system = node-wide |

`memory_limits` respects cgroup/SLURM `--mem` constraints, so "available
memory" is the *job's* limit, not physical RAM.

## I/O — bytes vs. chars

The I/O collector reports **two different counter families** from
`/proc/<pid>/io` — understanding the difference explains "zero I/O"
reports on network filesystems:

| Key | Column | Meaning |
|-----|--------|---------|
| `io_read` / `io_write` | `io_read`, `io_write` | **Block-layer bytes** (`read_bytes`/`write_bytes`) — data actually moved to/from storage devices |
| `io_read_chars` / `io_write_chars` | `io_read_chars`, `io_write_chars` | **VFS-layer bytes** (`rchar`/`wchar`) — bytes passed through `read()`/`write()` calls, regardless of target |
| `io_read_ops` / `io_write_ops` | `io_read_count`, `io_write_count` | Syscall counts |

Writes to **NFS, Lustre, tmpfs, or anything that never hits a block
device** increment `*_chars` but leave `io_read`/`io_write` at 0. If
`chars` are non-zero while `bytes` are 0, your I/O is real but goes to a
network/memory filesystem.

## Network (`net_*` — optional collector)

| Key | Column | Scope |
|-----|--------|-------|
| `net_bytes_sent`, `net_bytes_recv` | rates in bytes/s | **Node-wide** sum over all physical NICs via `psutil.net_io_counters(pernic=True)`; **`lo` excluded** (localhost traffic, SSH tunnels, local MPI) |
| `net_packets_sent`, `net_packets_recv` | packets/s | same |

`process` level reports zeros (no per-process NIC counters on Linux);
`user`/`slurm`/`system` report identical **node-wide** totals — they
include *all* traffic on the node, not just your job's.

## InfiniBand (`ib_*` — optional collector)

| Key | Column | Scope |
|-----|--------|-------|
| `ib_bytes_sent`, `ib_bytes_recv` | bytes/s | **Node-wide** sum over all HCA ports from `/sys/class/infiniband/*/ports/*/counters` (`port_*_data`, converted from 4-byte units) |
| `ib_packets_sent`, `ib_packets_recv` | packets/s | `port_*_packets` |

Covers RDMA traffic (e.g. MPI over IB/Omni-Path) that **bypasses the
kernel socket layer** and is invisible to `net_*`. No per-job attribution
exists — counters reflect all jobs on the node. On nodes without IB
hardware all values stay 0.

### `net_vs_disk_read`

Composite metric plotting disk read vs. network receive — useful to tell
"no disk I/O" from "data came over the wire".

---

## Enabling optional collectors

`network` and `infiniband` are registered under `optional_collectors` in
`collectors.yaml` and only built when a monitor opts in via
`extra_collectors` — the `slurm_multinode` backend enables both
automatically. On other backends, request them via the monitor's
`extra_collectors=["network", "infiniband"]` parameter.

When matching `net_*`/`ib_*` columns exist in the data, the plot dropdown
includes their subsets automatically.
