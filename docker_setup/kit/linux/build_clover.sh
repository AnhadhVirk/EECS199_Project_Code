#!/usr/bin/env bash
# User-space build. System dependencies must already be installed.
# On HPC3 use /work/stack in the container, and restore it at the same path later.
set -euo pipefail
CLOVER_STACK_ROOT=${1:?Usage: build_clover.sh ABSOLUTE_STACK_ROOT}
CLOVER_KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
CLOVER_BUILD_JOBS=${CLOVER_BUILD_JOBS:-2}
[[ $CLOVER_STACK_ROOT == /* && $CLOVER_STACK_ROOT != *' '* ]] || { echo 'Use an absolute path without spaces.' >&2; exit 2; }
[[ ! -e $CLOVER_STACK_ROOT ]] || { echo 'Choose an unused stack directory. This script does not overwrite builds.' >&2; exit 2; }
[[ -r /opt/ros/noetic/setup.bash ]] || { echo 'ROS Noetic is missing.' >&2; exit 2; }
mkdir -p "$CLOVER_STACK_ROOT/catkin_ws/src"
set +u
source /opt/ros/noetic/setup.bash
set -u
cd "$CLOVER_STACK_ROOT/catkin_ws/src"
git clone --no-checkout https://github.com/CopterExpress/clover.git
git -C clover checkout dd9de11593f9ad23969cdd1315ee88b3520ec0b5
git clone --depth 1 https://github.com/CopterExpress/ros_led.git
git clone --depth 1 https://github.com/ethz-asl/mav_comm.git
cp -a "$CLOVER_KIT/clover_vla_sim" .
git clone --recursive --branch v1.13.3 --depth 1 https://github.com/PX4/PX4-Autopilot.git "$CLOVER_STACK_ROOT/PX4-Autopilot"
ln -s "$CLOVER_STACK_ROOT/PX4-Autopilot" PX4-Autopilot
ln -s "$CLOVER_STACK_ROOT/PX4-Autopilot/Tools/sitl_gazebo" sitl_gazebo
git clone --depth 1 https://github.com/CopterExpress/clover_vm.git "$CLOVER_STACK_ROOT/clover_vm_sources"
cd "$CLOVER_STACK_ROOT/PX4-Autopilot/Tools/sitl_gazebo"
git apply --check "$CLOVER_STACK_ROOT/clover_vm_sources/assets/patches/sitl_gazebo.patch"
git apply "$CLOVER_STACK_ROOT/clover_vm_sources/assets/patches/sitl_gazebo.patch"
ln -s "$CLOVER_STACK_ROOT"/catkin_ws/src/clover/clover_simulation/airframes/* "$CLOVER_STACK_ROOT/PX4-Autopilot/ROMFS/px4fmu_common/init.d-posix/airframes/"
cd "$CLOVER_STACK_ROOT/catkin_ws"
catkin_make mavlink_c_generate -DCATKIN_WHITELIST_PACKAGES=px4 -j"$CLOVER_BUILD_JOBS"
ln -s . build/mavlink/mavlink
catkin_make -DCATKIN_WHITELIST_PACKAGES= -j"$CLOVER_BUILD_JOBS"
{
  for CLOVER_REPO in "$CLOVER_STACK_ROOT/catkin_ws/src/clover" "$CLOVER_STACK_ROOT/catkin_ws/src/ros_led" "$CLOVER_STACK_ROOT/catkin_ws/src/mav_comm" "$CLOVER_STACK_ROOT/PX4-Autopilot" "$CLOVER_STACK_ROOT/clover_vm_sources"; do
    printf '%s ' "$CLOVER_REPO"
    git -C "$CLOVER_REPO" rev-parse HEAD
  done
  python3 -m pip freeze
  dpkg-query -W
} > "$CLOVER_STACK_ROOT/build-manifest.txt"
echo "Built $CLOVER_STACK_ROOT/catkin_ws. Source its devel/setup.bash and /usr/share/gazebo/setup.sh."
