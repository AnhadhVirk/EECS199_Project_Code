#!/bin/bash
set -eo pipefail
module load "${SINGULARITY_MODULE:-singularity}"
set -u
here=$(cd "$(dirname "$0")" && pwd)
base=${BASE:-/pub/$USER/uavflow}
export SINGULARITYENV_HF_LEROBOT_HOME=/work/lerobot
export SINGULARITYENV_OPENPI_DATA_HOME=/work/cache/openpi
export SINGULARITYENV_HF_HOME=/work/cache/huggingface
if [[ -v CUDA_VISIBLE_DEVICES ]]; then export SINGULARITYENV_CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"; fi
exec singularity exec --cleanenv --nv --bind "$base:/work,$here:/kit:ro" --pwd /work "${TRAIN_SIF:-$base/v2-train.sif}" /opt/openpi/.venv/bin/python -u /kit/serve_stdio.py "$@"
