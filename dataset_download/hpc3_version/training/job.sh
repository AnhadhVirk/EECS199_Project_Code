#!/bin/bash
set -eo pipefail
module load "${SINGULARITY_MODULE:-singularity}"
set -u
base="${BASE:-/pub/$USER/uavflow}"
mkdir -p "$base/training" "$base/cache"
kit="${SLURM_SUBMIT_DIR:-$PWD}"
gpu=()
case "${1##*/}" in
    train.py|train_with_logging.py) gpu=(--nv) ;;
esac
export SINGULARITYENV_HF_LEROBOT_HOME=/work/lerobot
export SINGULARITYENV_HF_HOME=/work/cache/huggingface
export SINGULARITYENV_HF_TOKEN_PATH="$HOME/.cache/huggingface/token"
export SINGULARITYENV_OPENPI_DATA_HOME=/work/cache/openpi
export SINGULARITYENV_OMP_NUM_THREADS=1
export SINGULARITYENV_XLA_PYTHON_CLIENT_MEM_FRACTION="${XLA_PYTHON_CLIENT_MEM_FRACTION:-0.90}"
if [[ -n ${CUDA_VISIBLE_DEVICES:-} ]]; then export SINGULARITYENV_CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"; fi
if [[ -n ${SLURM_JOB_GPUS:-} ]]; then export SINGULARITYENV_SLURM_JOB_GPUS="$SLURM_JOB_GPUS"; fi
exec singularity exec --cleanenv "${gpu[@]}" --bind "$base:/work,$kit:/kit:ro" --pwd /work "${TRAIN_SIF:-$base/v2-train.sif}" /opt/openpi/.venv/bin/python "/kit/$1" "${@:2}"
