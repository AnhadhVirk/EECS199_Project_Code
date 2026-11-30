#!/usr/bin/env bash
set -eo pipefail
export HOME=/home/clover
export ROS_HOME=/workspace/state/home
export ROS_LOG_DIR=/workspace/logs/ros
export XDG_CACHE_HOME=/workspace/cache
export XDG_RUNTIME_DIR=/workspace/state/xdg
source /opt/clover/stack/catkin_ws/devel/setup.bash
source /usr/share/gazebo/setup.sh
case "${1:?service name required}" in
  physics)
    # Software rendering only for Gazebo cameras; Unreal keeps hardware Vulkan.
    exec xvfb-run -a -s '-screen 0 640x480x24' env       LIBGL_ALWAYS_SOFTWARE=1 __GLX_VENDOR_LIBRARY_NAME=mesa       roslaunch clover_vla_sim simulator.launch gui:=false front_gazebo:=false
    ;;
  renderer)
    exec bash "${CLOVER_RENDER_EXE:-/workspace/renderer/Blocks.sh}"       -RenderOffScreen -vulkan -graphicsadapter="${CLOVER_UE_ADAPTER:-0}"       -settings=/workspace/config/airsim_settings.json -nosound -windowed -ResX=640 -ResY=480
    ;;
  bridge)
    # Both services must be ready; startup can take minutes while shaders compile.
    ready=false
    for ((i=0; i<180; i++)); do
      if rosservice info /gazebo/get_link_state >/dev/null 2>&1 &&         /opt/clover-render-venv/bin/python -c 'import airsim; c=airsim.VehicleClient(ip="127.0.0.1", port=41451, timeout_value=2); assert c.ping()' >/dev/null 2>&1; then
        ready=true; break
      fi
      sleep 2
    done
    "$ready" || { echo 'Gazebo/AirSim readiness timed out.' >&2; exit 1; }
    exec roslaunch clover_vla_sim renderer.launch       python:=/opt/clover-render-venv/bin/python host:=127.0.0.1 port:=41451 hz:="${CLOVER_RENDER_HZ:-5}"
    ;;
  *) echo 'Unknown service' >&2; exit 2 ;;
esac
