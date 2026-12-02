#!/bin/bash
#SBATCH -p standard
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --time=24:00:00
set -eu
export BASE="${BASE:-/pub/$USER/uavflow}"
export HF_HOME="$BASE/hf-cache"
mkdir -p "$BASE/raw"
"${UAVFLOW_ENV:-/pub/$USER/envs/uavflow-convert}/bin/python" - <<'PY'
import os
from huggingface_hub import snapshot_download
snapshot_download("wangxiangyu0814/UAV-Flow",repo_type="dataset",
    revision="262d4cfa1ae05d578204583414c085c88ef2cfe7",allow_patterns="train-*-of-00054.parquet",
    local_dir=os.path.join(os.environ["BASE"],"raw"),max_workers=8)
PY
