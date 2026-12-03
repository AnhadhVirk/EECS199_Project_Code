#!/bin/bash
set -eo pipefail
module load "${SINGULARITY_MODULE:-singularity}"
set -u
base="${BASE:-/pub/$USER/uavflow}"
mkdir -p "$base/training" "$base/cache"
kit="${SLURM_SUBMIT_DIR:-$PWD}"
gpu=()
case "${1##*/}" in
    train.py|train_with_logging.py|train_lora.py) gpu=(--nv) ;;
esac
export SINGULARITYENV_HF_LEROBOT_HOME=/work/lerobot
export SINGULARITYENV_HF_HOME=/work/cache/huggingface
export SINGULARITYENV_HF_TOKEN_PATH="$HOME/.cache/huggingface/token"
export SINGULARITYENV_OPENPI_DATA_HOME=/work/cache/openpi
export SINGULARITYENV_OMP_NUM_THREADS=1
export SINGULARITYENV_XLA_PYTHON_CLIENT_MEM_FRACTION="${XLA_PYTHON_CLIENT_MEM_FRACTION:-0.90}"
if [[ -n ${CUDA_VISIBLE_DEVICES:-} ]]; then export SINGULARITYENV_CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"; fi
if [[ -n ${SLURM_JOB_GPUS:-} ]]; then export SINGULARITYENV_SLURM_JOB_GPUS="$SLURM_JOB_GPUS"; fi
scratch_bind=()
case "${1##*/}" in
    train.py|train_with_logging.py|train_lora.py|convert_clover.py)
        scratch_root="${TMP:-${TMPDIR:-}}"
        : "${scratch_root:?Set TMP or TMPDIR to a writable job scratch directory}"
        scratch=$(mktemp -d -- "$scratch_root/clover-training.XXXXXXXX")
        trap 'rm -rf -- "$scratch"' EXIT
        export SINGULARITY_TMPDIR="$scratch"
        scratch_bind=(--bind "$scratch:/tmp")
        export SINGULARITYENV_TMP=/tmp SINGULARITYENV_TMPDIR=/tmp SINGULARITYENV_TEMP=/tmp
        export SINGULARITYENV_PYTHONUNBUFFERED=1
        echo "Training scratch: $scratch (container /tmp)"
        ;;
esac

run_container() {
    singularity exec --cleanenv "${gpu[@]}" --bind "$base:/work,$kit:/kit:ro" "${scratch_bind[@]}" --pwd /work "${TRAIN_SIF:-$base/v2-train.sif}" /opt/openpi/.venv/bin/python "/kit/$1" "${@:2}"
}

if [[ ${#gpu[@]} == 0 || ${CLOVER_FULL_LOG:-0} == 1 ]]; then
    run_container "$@"
else
    # Filter known verbose messages only. pipefail preserves training failures.
    run_container "$@" 2>&1 | awk '
        /^\[.*\]\.value: \(.*\)@/ { next }
        / \[I\] / && /Created BasePyTreeCheckpointHandler:|CheckpointManager init:|Deferred registration for item:|Initialized registry DefaultCheckpointHandlerRegistry|CheckpointManager created,|Wrote Metadata=|Array name:|Wrote [0-9]+ array_metadata|Creating tmp directory |data_config: DataConfig/ { next }
        /slow_operation_alarm\.cc:[0-9]+\] (Trying algorithm |The operation took )/ || /^Trying algorithm eng[0-9]/ { next }
        / \[I\] Progress on:/ {
            if (++progress % 6 != 1 && $0 !~ /remaining:00:00/) next
        }
        { print; fflush() }
    '
fi
