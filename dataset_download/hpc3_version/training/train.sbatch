#!/bin/bash
#SBATCH -p free-gpu32
#SBATCH --gres=gpu:RTX6000:2
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=90G
#SBATCH --time=24:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
echo "Node: ${SLURM_NODELIST:-unknown}; allocated GPUs: ${SLURM_JOB_GPUS:-unknown}"
bash job.sh train_with_logging.py "$@"
