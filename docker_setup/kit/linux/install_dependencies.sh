#!/usr/bin/env bash
# Run only on an authorized Ubuntu 20.04 builder, or during a SIF %post build.
# This installs packages. It has not been executed/validated end-to-end here.
set -euo pipefail
if [[ $EUID -ne 0 ]]; then
  echo 'Needs root on an authorized Ubuntu 20.04 builder. HPC3 users: give the recipe to RCIC.' >&2
  exit 1
fi
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 20.04 ]] || { echo 'Requires Ubuntu 20.04.' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl gnupg lsb-release software-properties-common
add-apt-repository -y universe
if [[ ! -r /opt/ros/noetic/setup.bash ]]; then
  curl -fsSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key -o /tmp/clover_ros.key
  gpg --dearmor --yes -o /usr/share/keyrings/clover-ros-keyring.gpg /tmp/clover_ros.key
  echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/clover-ros-keyring.gpg] http://packages.ros.org/ros/ubuntu focal main' > /etc/apt/sources.list.d/clover-ros1.list
fi
apt-get update
apt-get install -y --no-install-recommends \
  ros-noetic-desktop ros-noetic-gazebo-ros-pkgs ros-noetic-gazebo-plugins \
  ros-noetic-mavros ros-noetic-mavros-extras ros-noetic-cv-bridge \
  ros-noetic-xacro ros-noetic-image-view ros-noetic-rqt-image-view \
  python3-rosdep python3-pip python3-venv python3-dev python3-numpy python3-yaml \
  python3-setuptools python3-wheel build-essential git cmake ninja-build \
  astyle cppcheck file gdb lcov libxml2-dev libxml2-utils rsync shellcheck \
  unzip zip bc libeigen3-dev libgazebo11-dev libgstreamer-plugins-base1.0-dev \
  gstreamer1.0-plugins-base gstreamer1.0-plugins-good libopencv-dev \
  pkg-config protobuf-compiler libprotobuf-dev libimage-exiftool-perl \
  libvulkan1 vulkan-tools mesa-utils libgl1-mesa-dri libglx-mesa0 xvfb xauth \
  libxrandr2 libxinerama1 libxcursor1 libxi6 libasound2 libpulse0 libsdl2-2.0-0 \
  libnss3 libglib2.0-0 libxss1 tmux iproute2
set +u
source /opt/ros/noetic/setup.bash
set -u
[[ -e /etc/ros/rosdep/sources.list.d/20-default.list ]] || rosdep init
rosdep update --include-eol-distros
CLOVER_DEP_SRC=$(mktemp -d /tmp/clover-deps.XXXXXX)
git clone --no-checkout https://github.com/CopterExpress/clover.git "$CLOVER_DEP_SRC/clover"
git -C "$CLOVER_DEP_SRC/clover" checkout dd9de11593f9ad23969cdd1315ee88b3520ec0b5
git clone --depth 1 https://github.com/CopterExpress/ros_led.git "$CLOVER_DEP_SRC/ros_led"
git clone --depth 1 https://github.com/ethz-asl/mav_comm.git "$CLOVER_DEP_SRC/mav_comm"
rosdep install --from-paths "$CLOVER_DEP_SRC" --ignore-src --rosdistro noetic -y
cat > /opt/clover-build-constraints.txt <<'EOF'
empy==3.3.4
numpy==1.24.4
setuptools<70
EOF
curl -fsSL https://raw.githubusercontent.com/PX4/PX4-Autopilot/v1.13.3/Tools/setup/requirements.txt -o "$CLOVER_DEP_SRC/px4-requirements.txt"
# PX4's old matplotlib specifier is rejected by recent pip. 24.0 is intentional.
python3 -m pip install --no-cache-dir 'pip==24.0' 'setuptools<70' wheel
python3 -m pip install --no-cache-dir -c /opt/clover-build-constraints.txt \
  -r "$CLOVER_DEP_SRC/px4-requirements.txt" -r "$CLOVER_DEP_SRC/clover/clover/requirements.txt"
bash /opt/ros/noetic/lib/mavros/install_geographiclib_datasets.sh
# Remove only this script's private, freshly-created dependency scratch tree.
rm -rf -- "$CLOVER_DEP_SRC"
