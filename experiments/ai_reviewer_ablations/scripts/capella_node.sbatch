#!/bin/bash
#SBATCH --job-name=ablations-node
#SBATCH --partition=capella
#SBATCH --nodes=1
#SBATCH --ntasks=14
#SBATCH --cpus-per-task=4
#SBATCH --gres=gpu:4
#SBATCH --mem=600G
#SBATCH --time=24:00:00
#SBATCH --output=slurm_logs/%x-%j.out

# A whole capella node for a CPU-only suite, sharded inside one job.
#
#   sbatch --reservation=p_scads_187 --account=p_scads --time=20:00:00 \
#       scripts/capella_node.sbatch suite=ecco_edit protocol=paper run_id=...
#
# Capella accepts GPU jobs only, so a CPU-only array (capella.sbatch with
# --gres=none) is refused at submission. This job takes the node's GPUs to be
# admitted and hides them again from every shard: each shard is a job step
# with --gres=none, so its hardware context reports no GPU, as on Barnard.
# One step per task, each bound to its own SLURM_CPUS_PER_TASK cores.
set -euo pipefail

VENV=/data/horse/ws/albu670g-jumper/kernels/jumper-capella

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

export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK}"
# NVML ignores this, the step's --gres=none is what hides the devices; this
# only keeps CUDA itself from finding one should a device node leak through.
export CUDA_VISIBLE_DEVICES=""

echo "shards: ${SLURM_NTASKS} x ${SLURM_CPUS_PER_TASK} cores"
srun --ntasks="${SLURM_NTASKS}" --cpus-per-task="${SLURM_CPUS_PER_TASK}" \
    --gres=none \
    --cpu-bind=verbose,cores \
    --output="slurm_logs/%x-%j-shard%t.out" \
    bash -c 'exec python -m jumper_ablations.cli.run \
        "shard.index=${SLURM_PROCID}" "shard.count=${SLURM_NTASKS}" "$@"' \
    shard "$@"
