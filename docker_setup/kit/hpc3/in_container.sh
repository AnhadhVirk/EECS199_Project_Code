#!/usr/bin/env bash
# Invoke inside an existing Slurm allocation. This never requests more resources.
set -euo pipefail
: "${SLURM_JOB_ID:?Run inside a Slurm allocation}"
: "${TMPDIR:?Slurm must provide TMPDIR; do not reset it}"
CLOVER_ROOT=${CLOVER_ROOT:-/pub/$USER/clover_vla}
CLOVER_JOB_WORK=${CLOVER_JOB_WORK:-$TMPDIR/clover_vla}
CLOVER_SIF=${CLOVER_SIF:-$CLOVER_ROOT/images/clover20.sif}
CLOVER_GPU_ARGS=()
case ${1:-} in
  --gpu) CLOVER_GPU_ARGS=(--nv); shift ;;
  --cpu) shift ;;
  *) echo 'Usage: in_container.sh --gpu|--cpu COMMAND [ARGS...]' >&2; exit 2 ;;
esac
[[ $# -gt 0 && -r $CLOVER_SIF && -d $CLOVER_ROOT ]] || { echo 'Missing command, SIF, or project directory.' >&2; exit 2; }
mkdir -p "$CLOVER_JOB_WORK"/{cache,logs,ros,data,run}
chmod 700 "$CLOVER_JOB_WORK/run"
# Preserve the scheduler's CUDA mask. It is not a Vulkan adapter selector.
if [[ -n ${CUDA_VISIBLE_DEVICES+x} ]]; then
  export SINGULARITYENV_CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"
fi
export SINGULARITYENV_ROS_MASTER_URI=${ROS_MASTER_URI:-http://127.0.0.1:11311}
export SINGULARITYENV_GAZEBO_MASTER_URI=${GAZEBO_MASTER_URI:-http://127.0.0.1:11345}
export SINGULARITYENV_ROS_IP=127.0.0.1
export SINGULARITYENV_ROS_HOME=/work/ros
export SINGULARITYENV_ROS_LOG_DIR=/work/logs/ros
export SINGULARITYENV_XDG_CACHE_HOME=/work/cache
export SINGULARITYENV_XDG_RUNTIME_DIR=/work/run
export SINGULARITYENV_CLOVER_STACK_ROOT=/work/stack
export SINGULARITYENV_CLOVER_RENDER_PYTHON=/opt/clover-render-venv/bin/python
export SINGULARITYENV_CLOVER_RPC_PORT=${CLOVER_RPC_PORT:-41451}
exec singularity exec --cleanenv "${CLOVER_GPU_ARGS[@]}" \
  --bind "$CLOVER_ROOT:/workspace" --bind "$CLOVER_JOB_WORK:/work" \
  --pwd /work "$CLOVER_SIF" "$@"
