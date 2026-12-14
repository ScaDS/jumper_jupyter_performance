#!/bin/bash
#SBATCH --job-name=ablations-node
#SBATCH --partition=capella
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=56
#SBATCH --gres=gpu:4
#SBATCH --mem=600G
#SBATCH --time=24:00:00
#SBATCH --output=slurm_logs/%x-%j.out

# A whole capella node for a CPU-only suite, sharded inside one job.
#
#   sbatch --reservation=p_scads_187 --account=p_scads --time=20:00:00 \
#       scripts/capella_node.sbatch suite=ecco_edit protocol=paper run_id=...
#
# Capella admits GPU jobs only, and its submit filter checks every srun step
# the same way: a step without a GPU is refused, and a step may take at most
# 14 cores per GPU. So neither a CPU-only array nor CPU-only steps get in.
# This job takes the node's four GPUs (14 cores each, the most allowed) and
# starts the shards itself, each pinned with taskset to cores of its own. The
# GPUs stay unused; protocol.hide_gpus keeps the monitor from reporting them.
#
# SHARD_CORES (default 4) sets the cores per shard; the node's cores are cut
# into as many shards as fit. A shard that dies leaves the others running, and
# rerunning with the same run_id picks up what it did not finish.
set -euo pipefail

VENV=/data/horse/ws/albu670g-jumper/kernels/jumper-capella
SHARD_CORES="${SHARD_CORES:-4}"

EXPERIMENT="${ABLATIONS_ROOT:-${SLURM_SUBMIT_DIR:-$PWD}}"
if [[ ! -d "${EXPERIMENT}/jumper_ablations" ]]; then
    echo "no experiment at '${EXPERIMENT}'; submit from its directory or" \
         "set ABLATIONS_ROOT" >&2
    exit 1
fi

module load release/2026 GCC/14.2.0 OpenMPI/5.0.7 \
    PyTorch/2.9.1-CUDA-12.8.0 FFmpeg/7.1.1
source "${VENV}/bin/activate"
cd "${EXPERIMENT}"

if [[ -z "${JUMPER_AI_API_KEY:-}" ]]; then
    echo "JUMPER_AI_API_KEY is unset; export it before sbatch" >&2
    exit 1
fi
if ! curl -sf -o /dev/null --max-time 20 \
        -H "Authorization: Bearer ${JUMPER_AI_API_KEY}" \
        https://llm.scads.ai/v1/models; then
    echo "llm.scads.ai is not reachable from $(hostname)" >&2
    exit 1
fi

DEFAULT_STORAGE=/data/horse/ws/albu670g-jumper/ablations
export JUMPER_ABLATION_STORAGE="${JUMPER_ABLATION_STORAGE:-$DEFAULT_STORAGE}"
mkdir -p "${JUMPER_ABLATION_STORAGE}" slurm_logs
echo "storage: ${JUMPER_ABLATION_STORAGE}"
df -h "${JUMPER_ABLATION_STORAGE}" | tail -1

export OMP_NUM_THREADS="${SHARD_CORES}"

# The cores this job may use, as Slurm's cgroup hands them out - not 0..55:
# the node keeps eight cores for itself, spread over its sockets.
mapfile -t CORES < <(
    python -c 'import os; print(*sorted(os.sched_getaffinity(0)), sep="\n")'
)
COUNT=$(( ${#CORES[@]} / SHARD_CORES ))
if (( COUNT < 1 )); then
    echo "${#CORES[@]} cores cannot hold a ${SHARD_CORES}-core shard" >&2
    exit 1
fi
echo "cores: ${#CORES[@]} -> ${COUNT} shards x ${SHARD_CORES}"

PIDS=()
for (( index = 0; index < COUNT; index++ )); do
    mine=$(IFS=,; echo "${CORES[*]:index*SHARD_CORES:SHARD_CORES}")
    log="slurm_logs/${SLURM_JOB_NAME}-${SLURM_JOB_ID}-shard${index}.out"
    echo "shard ${index}: cores ${mine} -> ${log}"
    taskset -c "${mine}" \
        python -m jumper_ablations.cli.run \
            "shard.index=${index}" "shard.count=${COUNT}" "$@" \
        >"${log}" 2>&1 &
    PIDS+=($!)
done

FAILED=0
for pid in "${PIDS[@]}"; do
    wait "${pid}" || FAILED=$((FAILED + 1))
done
echo "shards finished, ${FAILED} of ${COUNT} with an error"
exit $(( FAILED > 0 ))
