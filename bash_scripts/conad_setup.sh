#!/usr/bin/env bash
set -euo pipefail

conda create --yes --name rcpsl_env python=3.12 pip
conda run --name rcpsl_env python -m pip install "huggingface_hub>=0.23,<2"

echo "Activate with: conda activate rcpsl_env"
