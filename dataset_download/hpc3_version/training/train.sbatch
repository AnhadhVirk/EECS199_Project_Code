#!/bin/bash
#SBATCH -p gpu
#SBATCH --gres=gpu:A100:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=90G
#SBATCH --time=24:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
bash job.sh train_with_logging.py "$@"
