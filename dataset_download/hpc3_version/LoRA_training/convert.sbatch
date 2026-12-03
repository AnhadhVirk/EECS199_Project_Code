#!/bin/bash
#SBATCH -p standard
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --time=12:00:00
set -eu
cd "$SLURM_SUBMIT_DIR"
bash job.sh convert_clover.py "$@"
