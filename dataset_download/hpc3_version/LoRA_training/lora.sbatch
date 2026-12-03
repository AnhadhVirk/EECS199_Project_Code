#!/bin/bash
#SBATCH -p gpu32
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:RTX6000:1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=12:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
bash job.sh train_lora.py "$@"
