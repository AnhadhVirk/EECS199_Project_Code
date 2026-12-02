#!/bin/bash
#SBATCH --job-name=uavflow
#SBATCH --partition=standard
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=24:00:00
#SBATCH --output=uavflow-%j.log

set -eo pipefail
module load "${UAVFLOW_CONDA_MODULE:-miniconda3/23.5.2}"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "${UAVFLOW_ENV:-/pub/$USER/envs/uavflow-convert}"
set -u
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONNOUSERSITE=1
export PYTHONUNBUFFERED=1

# Parse output directory from arguments
OUTPUT_DIR=""
for arg in "$@"; do
    if [[ "$arg" == "--output" ]]; then
        READ_NEXT=1
    elif [[ "${READ_NEXT:-0}" == "1" ]]; then
        OUTPUT_DIR="$arg"
        break
    fi
done

# If output directory specified, check for stale .inprogress marker
if [[ -n "$OUTPUT_DIR" ]]; then
    OUTPUT_DIR=$(cd "$(dirname "$OUTPUT_DIR")" && pwd -P)/$(basename "$OUTPUT_DIR")
    INPROGRESS="${OUTPUT_DIR}.inprogress"
    
    if [[ -d "$INPROGRESS" ]] && [[ ! -d "$OUTPUT_DIR" ]]; then
        echo "⚠️  Found stale .inprogress marker from previous conversion attempt"
        echo "   Path: $INPROGRESS"
        echo ""
        echo "Options:"
        echo "  1. Remove stale marker and retry:"
        echo "     rm -rf '$INPROGRESS'"
        echo "     sbatch convert.sbatch $@"
        echo ""
        echo "  2. Use different output directory:"
        echo "     sbatch convert.sbatch --output <new_path> $@"
        echo ""
        exit 1
    fi
fi

# Submit from the directory containing convert_uavflow.py. All CLI args pass through.
exec python "$SLURM_SUBMIT_DIR/convert_uavflow.py" \
  --workers "$(( SLURM_CPUS_PER_TASK > 1 ? SLURM_CPUS_PER_TASK - 1 : 1 ))" "$@"
