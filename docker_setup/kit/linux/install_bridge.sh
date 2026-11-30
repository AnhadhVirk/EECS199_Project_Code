#!/usr/bin/env bash
# Run as your ordinary user on native Ubuntu, or as root inside SIF %post.
set -euo pipefail
CLOVER_CLIENT_ROOT=${1:?Usage: install_bridge.sh ABSOLUTE_CLIENT_DIR ABSOLUTE_VENV_DIR}
CLOVER_VENV_ROOT=${2:?Supply an absolute virtualenv directory}
[[ $CLOVER_CLIENT_ROOT == /* && $CLOVER_VENV_ROOT == /* ]] || exit 2
[[ ! -e $CLOVER_CLIENT_ROOT && ! -e $CLOVER_VENV_ROOT ]] || { echo 'Choose new client/venv paths; existing paths are preserved.' >&2; exit 2; }
git clone --filter=blob:none --no-checkout https://github.com/CodexLabsLLC/Colosseum.git "$CLOVER_CLIENT_ROOT"
git -C "$CLOVER_CLIENT_ROOT" sparse-checkout init --cone
git -C "$CLOVER_CLIENT_ROOT" sparse-checkout set PythonClient
git -C "$CLOVER_CLIENT_ROOT" checkout 9b00dbf66d1979fab5f9900a4a7edb54482e2db4
python3 -m venv --system-site-packages "$CLOVER_VENV_ROOT"
"$CLOVER_VENV_ROOT/bin/python" -m pip install --no-cache-dir 'pip==24.0' 'setuptools<70' wheel
"$CLOVER_VENV_ROOT/bin/python" -m pip install --no-cache-dir 'numpy==1.24.4' 'opencv-contrib-python==4.8.1.78' 'msgpack-rpc-python==0.4.1'
"$CLOVER_VENV_ROOT/bin/python" -m pip install --no-cache-dir --no-deps --no-build-isolation -e "$CLOVER_CLIENT_ROOT/PythonClient"
set +u
source /opt/ros/noetic/setup.bash
set -u
"$CLOVER_VENV_ROOT/bin/python" -c 'import rospy, cv_bridge, airsim; print("Bridge imports OK")'
