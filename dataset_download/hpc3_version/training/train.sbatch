#!/bin/bash
#SBATCH --partition=free-gpu32     
#SBATCH --gres=gpu:RTX6000:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=90G
#SBATCH --time=24:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
bash job.sh train_with_logging.py "$@"
