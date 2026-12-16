#!/bin/bash
#SBATCH --job-name=nojump_multinode
#SBATCH --output=nojump_multinode_%j.out
#SBATCH --error=nojump_multinode_%j.err
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=1
#SBATCH --exclusive          # whole node per task -> workload can use all CPUs-1
#SBATCH --time=00:30:00
#SBATCH --mem=48G            # must exceed the 32 GB memory-fill phase
#SBATCH --gres=gpu:1         # remove this line on CPU-only partitions

module load release/2026 GCCcore/14.2.0 GCC/14.2.0 OpenMPI/5.0.7 PyTorch/2.9.1-CUDA-12.8.0

PROJECT_ROOT="/data/horse/ws/s4122485-noJUmP"
source "$PROJECT_ROOT/venv/bin/activate"

echo "=============================================="
echo "noJUmP Multi-Node Demo (SLURM)"
echo "=============================================="
echo "Job ID:     $SLURM_JOB_ID"
echo "Nodes:      $SLURM_JOB_NODELIST"
echo "CPUs/task:  $SLURM_CPUS_PER_TASK"
echo "Start time: $(date)"
echo "Args:       $*"
echo "=============================================="

cd "$PROJECT_ROOT/jumper_jupyter_performance/demos/noJUmP"
python run_demo_multinode.py "$@"

echo ""
echo "Demo finished at $(date)"
echo "Outputs saved to run_multinode_<timestamp>_job${SLURM_JOB_ID}/ subdirectory:"
echo "  - perf_plot_slurm.jpeg"
echo "  - perf_data_slurm.pkl"
echo "  - perf_data_slurm.csv"
echo "  - session/"
