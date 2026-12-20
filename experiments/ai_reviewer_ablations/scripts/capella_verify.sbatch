#!/bin/bash
#SBATCH --job-name=verify
#SBATCH --partition=capella
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=14
#SBATCH --gres=gpu:1
#SBATCH --mem=64G
#SBATCH --time=24:00:00
#SBATCH --output=slurm_logs/%x-%j.out

# cli.verify on Capella, the node type the run itself was measured on.
#
#   sbatch --account=p_scads scripts/capella_verify.sbatch \
#       target_run=<run id> verify_population=false
#
# Capella admits GPU jobs only, so this takes one GPU (14 cores, the most one
# GPU allows) and leaves it unused. cli.verify measures one program at a time,
# each in a fresh process; only the CodeNet spectrum runs several at once.
# It never calls the model, and a job that runs out of time is resubmitted
# as it is: everything already measured is kept.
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

DEFAULT_STORAGE=/data/horse/ws/albu670g-jumper/ablations
export JUMPER_ABLATION_STORAGE="${JUMPER_ABLATION_STORAGE:-$DEFAULT_STORAGE}"
mkdir -p slurm_logs
echo "storage: ${JUMPER_ABLATION_STORAGE}"

# The ECCO programs are single-threaded; keep numpy's pools from sizing
# themselves to the allocation.
export OMP_NUM_THREADS=1
export CUDA_VISIBLE_DEVICES=""

python -m jumper_ablations.cli.verify "$@"
