#!/bin/bash
#SBATCH -p standard
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=06:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
bash job.sh publish.py "$@"
