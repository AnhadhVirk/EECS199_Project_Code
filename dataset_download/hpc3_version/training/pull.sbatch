#!/bin/bash
#SBATCH -J pull-v2-train
#SBATCH --tmp=180G   
#SBATCH -p standard
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --mem=64G
#SBATCH --time=08:00:00
set -eo pipefail
module load "${SINGULARITY_MODULE:-singularity}"
set -u

base="${BASE:-/pub/$USER/uavflow}"
image="${TRAIN_IMAGE:-docker://anhadhv/clover-suite:v2-train}"
: "${TMPDIR:?Slurm TMPDIR is required for this pull job}"
mkdir -p "$base" "$TMPDIR/singularity-cache" "$TMPDIR/singularity-build"
export SINGULARITY_CACHEDIR="$TMPDIR/singularity-cache"
export SINGULARITY_TMPDIR="$TMPDIR/singularity-build"

echo "Image: $image"
echo "SIF destination: $base/v2-train.sif"
echo "Cache and temporary storage:"
df -h "$SINGULARITY_CACHEDIR" "$SINGULARITY_TMPDIR" "$base"
if [[ -e "$base/v2-train.sif" ]]; then
    echo "Destination exists; verify or move it before pulling again" >&2
    exit 1
fi
singularity pull "$base/v2-train.sif" "$image"
singularity exec "$base/v2-train.sif" /opt/openpi/.venv/bin/python -c 'import jax, openpi; print("JAX", jax.__version__)'
