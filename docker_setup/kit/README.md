# Clover 4 dual-camera Gazebo/Unreal guide: Ubuntu 20.04 and UCI HPC3

Revised 30 November 2026 for an Ubuntu 20.04 workstation with multiple RTX 2080s, only 5.8 GB free, and a UCI HPC3/Singularity route. This replaces the Windows/WSL instructions.

**Use HPC3 for the first complete setup if its GPU graphics checks pass.** Its larger storage is useful here. The workstation's 5.8 GB cannot accommodate a fresh full Clover/PX4/Unreal development installation. More GPUs do not fix disk capacity. Alternatively, add a large SSD/shared volume to the workstation and use the native route below.

This is a reference integration, not a tested installer or a complete Unreal project. The kit contains a forward camera and example bracket model, ROS launch files, a pose/image bridge, Linux build scripts, a Singularity dependency recipe, and HPC3 runtime helpers. It does not include Epic Engine source/binaries, environment assets, a trained VLA, or a physically fitted bracket CAD model. Runtime graphics, flight and performance must be validated on the actual machine.

## 1. Architecture and versions

Gazebo owns drone physics, contact geometry, PX4 sensors and the simulation clock. ROS Noetic exposes Clover's control API. Unreal renders the two policy cameras at poses supplied by the included bridge. Policy commands return through Clover into PX4.

Use Colosseum in **ComputerVision** mode. Its camera rig follows Gazebo; it must not run a second flight dynamics/controller loop. Both engines need a matching world: the bridge synchronizes the drone pose, not scene geometry or moving objects.

| Component | Selected baseline | Native workstation | HPC3 |
|---|---|---|---|
| OS user space | Ubuntu 20.04 / Python 3.8 | Native | Singularity SIF on Rocky host |
| ROS | Noetic / ROS 1 | Native | Inside SIF |
| Physics | Gazebo Classic 11 | Native | Inside SIF, writable per-job workspace |
| Autopilot | PX4 v1.13.3 | Clover VM baseline | Same baseline |
| Clover | `dd9de11593f9ad23969cdd1315ee88b3520ec0b5` | Source workspace | Archived build restored per job |
| Renderer | UE4.27.2 | Editor for authoring; packaged build for runs | Packaged Linux scene preferred |
| Plugin | Colosseum `ue4.27`, `9b00dbf66d1979fab5f9900a4a7edb54482e2db4` | Matching plugin/client | Same compiled plugin and client |
| VLA | Your checkpoint/framework | Separate environment/GPU | Separate suitable GPU workload |

UE4.27 is retained to match the inspected legacy integration, not because RTX cards cannot run UE5. PBR assets, lighting and good scene construction can provide useful visual realism without ray tracing. An UE5 integration would need its own matched plugin/build and validation.

ROS Noetic and Gazebo Classic are past end of life. Colosseum was archived in July 2026, and its main branch targets a different engine generation. Freeze working versions and archive the resulting runtime. This reproduces the existing Clover research stack; it is not a promise of ongoing upstream maintenance.

## 2. Storage and GPU decisions before installing

Interpret 5.8 GB as free disk space, not RAM or VRAM. Check each independently:

```bash
cat /etc/os-release
df -h "$HOME" /tmp
free -h
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv
```

If a larger volume exists, also run `df -h /actual/mount/path`. A quota can be more restrictive than filesystem free space.

| Situation | Practical next step |
|---|---|
| Only 5.8 GB free anywhere on workstation | Use it for editing/SSH; put simulation on HPC3 or add storage |
| Larger disk, administrator can install dependencies | Native Ubuntu route, section 3 |
| Larger disk but no sudo and missing system dependencies | Administrator-provided SIF; a venv cannot replace ROS/system libraries |
| HPC3 storage and compatible allocated GPU | Sections 4–5; validate Vulkan before Unreal |
| HPC3 CUDA works but graphics cannot be enabled | Train/process data on HPC3; render on a graphics workstation with adequate disk |

Epic's UE4 Linux source-build guide asks for at least **100 GB free**. I would budget **150–250 GB of working space** for engine, plugin, project, intermediate files and caches; this is an engineering allowance, not a measured minimum. Keep datasets separate. A packaged renderer may be much smaller, but measure its archive, unpacked files and runtime caches before choosing scratch resources. Do not assume it fits 5.8 GB.

Two 320×240 RGB streams at 20 Hz produce approximately 9.2 MB/s, or 33.2 GB/hour before overhead; 5.8 GB holds only about 10.5 minutes even with nothing else installed. Two 640×480 streams produce about 132.7 GB/hour. Compression helps by a scene-dependent amount.

A standard RTX 2080 has 8 GB VRAM. Start with one card rendering and another available for a workload that fits its own 8 GB. Neither Unreal nor a VLA automatically combines the memory of multiple cards. Multi-GPU throughput usually comes from independent processes/episodes or explicit distributed-model support.

## 3. Native Ubuntu 20.04 route, after adding storage

Use this section only when a suitable disk and system dependencies are available. Replace the example large-volume path with a real writable mount. Keep these variables consistent in each terminal.

```bash
export CLOVER_KIT="$HOME/Clover4_DualCamera_Unreal_Guide"
export CLOVER_ROOT="/actual/large/volume/clover_vla"
export CLOVER_STACK_ROOT="$CLOVER_ROOT/stack"
export CLOVER_DATA_ROOT="$CLOVER_ROOT/data"
export CLOVER_RENDER_PYTHON="$CLOVER_ROOT/render-venv/bin/python"
mkdir -p "$CLOVER_ROOT" "$CLOVER_DATA_ROOT"
df -h "$CLOVER_ROOT"
```

Extract the ZIP into `$CLOVER_KIT`. Inspect `linux/install_dependencies.sh` before running it. It installs Noetic, Gazebo, MAVROS, PX4 build prerequisites and graphics utilities on **Ubuntu 20.04 only**. It does not install a host NVIDIA driver or reboot the system. The workstation administrator should maintain its driver through the supported driver process.

```bash
sudo bash "$CLOVER_KIT/linux/install_dependencies.sh"
bash "$CLOVER_KIT/linux/install_bridge.sh" \
  "$CLOVER_ROOT/colosseum-client" "$CLOVER_ROOT/render-venv"
CLOVER_BUILD_JOBS=2 bash "$CLOVER_KIT/linux/build_clover.sh" "$CLOVER_STACK_ROOT"
source "$CLOVER_STACK_ROOT/catkin_ws/devel/setup.bash"
source /usr/share/gazebo/setup.sh
```

Do not run these sudo installation commands on HPC3. If ROS is already installed on the workstation, inspect missing packages and ask its administrator to install only those, or use the SIF route. The installer is a reference for fresh user space, not a storage-saving delta installer.

The source builder fetches Clover, `ros_led`, `mav_comm`, PX4 v1.13.3 and the official VM patch. It adds the Clover airframe, builds MAVLink first, applies the VM builder's MAVLink include symlink, then builds catkin including the custom camera package. Supporting revisions/package versions are recorded in `build-manifest.txt`. Clover and PX4 are pinned; supporting repositories remain external inputs until you archive a successful build.

The builder refuses to overwrite an existing stack directory. If compilation fails, retain the log and fix that dependency, then resume the appropriate build command manually in `catkin_ws`. Start with `-j2`; raise only within available RAM/CPU. Do not use an active Conda environment for this build.

The scripts use Empy 3.3.4 and NumPy 1.24.4 for Python 3.8/PX4. Noetic needs `rosdep update --include-eol-distros`. Historical apt/Python dependencies may still fail as archives change. Resolve the specific archive problem against official documentation or preserve a lab-tested image. Do not mix Ubuntu releases or disable signature checks.

On a desktop session:

```bash
glxinfo -B
vulkaninfo --summary
```

Hardware-accelerated Gazebo should identify the intended NVIDIA GPU, not llvmpipe. `gui:=false` hides Gazebo's client but does not remove camera rendering. For headless operation, use a supported X/OpenGL setup or the slower Xvfb/Mesa prototype path in section 5.

## 4. HPC3: storage, allocation and container preparation

**Yes, an HPC3 interactive compute shell can host this workflow.** Login shells are for submitting/monitoring jobs; run compilation, simulation and rendering within Slurm allocations. Singularity supplies Ubuntu user space while the node retains its kernel and NVIDIA driver.

RCIC currently documents **Rocky Linux 9.7**, not 6.9. Confirm with `cat /etc/os-release`; the container should report Ubuntu 20.04. Different host/container distributions are normal, but graphics-library compatibility still needs testing.

HPC3 documents a default 1 TB private allocation at `/pub/UCInetID`. Check your actual byte/chunk quota:

```bash
# On HPC3, using its normal login/access procedure:
cat /etc/os-release
dfsquotas "$USER" all
sinfo -o '%P %G'
export CLOVER_ROOT="/pub/$USER/clover_vla"
mkdir -p "$CLOVER_ROOT"/{kit,images,archives,renderer,data,logs,cache}
```

Copy the **contents** of the extracted kit into `$CLOVER_ROOT/kit`, so `$CLOVER_ROOT/kit/hpc3/in_container.sh` exists. Use `/pub` for SIFs, scene archives, completed bags/shards and checkpoints. Avoid millions of loose images there. Put temporary build trees, shader caches and PNG sequences on job-local scratch. `/pub` does not imply automatic backup; arrange backup of irreplaceable data using your lab's policy and RCIC's selective-backup facilities.

### Obtain the Ubuntu SIF once

HPC3 users do not have sudo/Docker access. RCIC directs users to submit a recipe and build instructions when administrative access is required. A `singularity shell` does not grant root or make a SIF writable. Do not assume `--fakeroot` is enabled.

Included files:

- `hpc3/clover20.def`: Ubuntu 20.04 + ROS/Gazebo/PX4 prerequisites, graphics utilities, Xvfb and the matching Python client.
- `linux/install_dependencies.sh` and `linux/install_bridge.sh`: inputs to the recipe.
- `hpc3/RCIC_build_request.md`: a concrete draft request for the image and graphics validation. Send it yourself if choosing this route.

An authorized administrator/external builder runs this **from the kit root**:

```bash
# Administrator/external builder only, not a normal HPC3 user command.
sudo singularity build clover20.sif hpc3/clover20.def
```

Place the image at `$CLOVER_ROOT/images/clover20.sif`. This is a dependency image: compile Clover/PX4 into writable storage next. It excludes Unreal binaries/assets. The recipe is statically checked but unbuilt here; historical dependencies or graphics bindings may require adjustment.

You may pull an already-built OCI/SIF supplied by your lab without a Docker daemon, inside a compute allocation. A bare Ubuntu/ROS image is not a complete Clover/PX4 simulator. No verified public all-in-one image is assumed.

### Request an interactive allocation

For initial graphics testing, request **one L40S**, if available to your account:

```bash
srun -p free-gpu32 --gres=gpu:L40S:1 \
  --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=32G \
  --time=01:00:00 --tmp=80G --pty /bin/bash -i
```

These resources are a starting budget for the combined prototype, not mandatory minima. Resize after measurement. A graphics probe needs less scratch; a large packaged scene may need more. Check partitions using `sinfo`. An arbitrary GPU allocated through `free-gpu` is not a guarantee of suitable Unreal graphics support. HPC3's GPUs are separate from your workstation's RTX 2080s.

Free jobs can be preempted. Use them for tests/resumable episodes; use your lab's appropriate allocated GPU account for production if available. Do not invent an account name or request multiple free GPUs for this test.

Inside the allocated shell:

```bash
hostname
nvidia-smi
module avail singularity
module load singularity/3.11.3   # choose an actually listed supported version
export CLOVER_ROOT="/pub/$USER/clover_vla"
export CLOVER_JOB_WORK="$TMPDIR/clover_vla"
export CLOVER_RUN="$CLOVER_ROOT/kit/hpc3/in_container.sh"
export SINGULARITY_CACHEDIR="$CLOVER_ROOT/cache/singularity"
export SINGULARITY_TMPDIR="$TMPDIR/singularity-tmp"
mkdir -p "$SINGULARITY_CACHEDIR" "$SINGULARITY_TMPDIR" "$CLOVER_JOB_WORK"
"$CLOVER_RUN" --cpu cat /etc/os-release
"$CLOVER_RUN" --gpu nvidia-smi
"$CLOVER_RUN" --gpu vulkaninfo --summary
```

**Do not reset `$TMPDIR`.** Slurm provides it and cleans up job-local files afterward. The helper binds the persistent project to `/workspace` and job work to `/work`, redirects ROS logs/XDG caches, and preserves the scheduler's CUDA mask.

`nvidia-smi` passing proves driver visibility, not rendering. `vulkaninfo` must enumerate a suitable allocated NVIDIA adapter. Surface warnings can occur without a desktop; assess device enumeration, then actual offscreen camera capture. If Vulkan fails, ask RCIC about NVIDIA ICD files and matching graphics libraries in this SIF. `--nv` primarily supplies CUDA support; a Docker-style capability variable alone does not repair legacy Singularity graphics bindings.

Validate one packaged scene before compiling a detailed environment.

### Build Clover once and archive it

Compilation does not require a GPU. Prefer a CPU allocation for the initial build:

```bash
# Submit from login after leaving any previous allocation:
srun -p free --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=32G \
  --time=04:00:00 --tmp=80G --pty /bin/bash -i
```

Load Singularity and set `CLOVER_ROOT`, `CLOVER_JOB_WORK` and `CLOVER_RUN` as above:

```bash
"$CLOVER_RUN" --cpu bash /workspace/kit/linux/build_clover.sh /work/stack
tar -C "$CLOVER_JOB_WORK" -czf "$CLOVER_ROOT/archives/clover-stack.tgz.partial" stack
mv "$CLOVER_ROOT/archives/clover-stack.tgz.partial" "$CLOVER_ROOT/archives/clover-stack.tgz"
sha256sum "$CLOVER_ROOT/images/clover20.sif" "$CLOVER_ROOT/archives/clover-stack.tgz"
```

Archive only a successful build. Use versioned names to preserve existing archives. Build paths/symlinks reference `/work/stack`, so restore there exactly. This supplies a writable PX4/catkin runtime without trying to modify the SIF.

In subsequent GPU jobs, initialize the variables and restore into fresh job storage:

```bash
tar -xzf "$CLOVER_ROOT/archives/clover-stack.tgz" -C "$CLOVER_JOB_WORK"
mkdir -p "$CLOVER_JOB_WORK/renderer"
# Create this packaged renderer using section 8 first:
tar -xzf "$CLOVER_ROOT/renderer/linux-runtime.tgz" -C "$CLOVER_JOB_WORK/renderer"
```

Check free space before extraction. Save archive hashes, engine/plugin revisions, scene manifest, rig JSON and GPU/driver details with each experiment.

## 5. Run Gazebo and Unreal on an HPC3 compute node

Keep physics, bridge and renderer on the **same allocated node** initially. Singularity normally shares host networking, so the processes communicate through localhost. No Docker port publishing is required. ROS/PX4 ports are not automatically isolated between jobs on a shared node.

Before starting the default single-drone stack:

```bash
"$CLOVER_RUN" --cpu python3 /workspace/kit/hpc3/check_ports.py
```

This checks expected default TCP/UDP ports, including ROS, Gazebo, AirSim and PX4, at that moment; it does not reserve them. If occupied, do not connect to or terminate another user's process. Use an administrator-supported isolated placement or configure the full ROS/Gazebo/PX4/MAVROS port set. This kit is not a multi-instance cluster launcher. Changing only `ROS_MASTER_URI` does not isolate PX4. Renderer-only workers can change `rig.json` `rpc_port`, `renderer.launch port:=...` and `offline_render.py --port ...` together.

### Start physics

Gazebo Classic cameras commonly need an X/OpenGL context even with `gui:=false`. For a first test, use a CPU-rendered downward camera under Xvfb, in a container invocation **without `--nv`**:

```bash
"$CLOVER_RUN" --cpu bash -c '
  source /work/stack/catkin_ws/devel/setup.bash
  source /usr/share/gazebo/setup.sh
  exec xvfb-run -a -s "-screen 0 640x480x24" \
    env LIBGL_ALWAYS_SOFTWARE=1 roslaunch clover_vla_sim simulator.launch \
      gui:=false front_gazebo:=false
' > "$CLOVER_JOB_WORK/logs/physics.log" 2>&1 &
CLOVER_PHYSICS_PID=$!
```

This trades speed for a simpler headless test and retains the stock down camera for optical flow. Measure real-time factor. For better performance, have RCIC validate hardware-accelerated OpenGL/X for Gazebo. X forwarding alone does not establish acceleration. Do not apply `LIBGL_ALWAYS_SOFTWARE=1` to Unreal.

For the camera/bracket diagnostic, temporarily use `front_gazebo:=true`. Expect higher CPU rendering cost.

### Start the packaged renderer

Unreal uses Vulkan to select its GPU. `CUDA_VISIBLE_DEVICES` alone is not reliable renderer selection. Use Vulkan/UE logs and PCI/UUID information to map your **allocated** GPU to its Vulkan adapter index. Set index 0 only if verified. Depending on configuration, `--nv` may expose other devices too. Ask RCIC if allocation mapping/isolation is ambiguous.

```bash
# Replace 0 with the verified Vulkan adapter index of your allocated GPU:
export CLOVER_UE_ADAPTER=0
export CLOVER_RENDER_EXE=Blocks.sh   # your actual packaged launcher filename
cp "$CLOVER_JOB_WORK/stack/catkin_ws/src/clover_vla_sim/config/airsim_settings.json" \
   "$CLOVER_JOB_WORK/settings.json"
"$CLOVER_RUN" --gpu bash "/work/renderer/$CLOVER_RENDER_EXE" \
  -RenderOffScreen -vulkan -graphicsadapter="$CLOVER_UE_ADAPTER" \
  -settings=/work/settings.json -nosound -windowed -ResX=640 -ResY=480 \
  > "$CLOVER_JOB_WORK/logs/unreal.log" 2>&1 &
CLOVER_RENDER_PID=$!
```

`-RenderOffScreen` retains rendering. **Do not use `-nullrhi`**, which disables it. Verify adapter selection in the UE log; flag behavior can depend on the build. If a package still requires a display, resolve its supported offscreen/X path with RCIC.

The pinned plugin supports `-settings=/absolute/path`, avoiding a shared home-directory settings file. The packaged map must start the AirSim game mode and include camera assets; a plain UE project does not expose this API.

### Start the bridge and inspect it

```bash
"$CLOVER_RUN" --cpu bash -c '
  source /work/stack/catkin_ws/devel/setup.bash
  exec roslaunch clover_vla_sim renderer.launch \
    python:=/opt/clover-render-venv/bin/python host:=127.0.0.1 port:=41451 hz:=5
' > "$CLOVER_JOB_WORK/logs/bridge.log" 2>&1 &
CLOVER_BRIDGE_PID=$!

"$CLOVER_RUN" --cpu bash -c '
  source /work/stack/catkin_ws/devel/setup.bash
  rostopic echo -n 1 /mavros/state
  rostopic echo -n 1 /vla/render/meta
'
```

Use `tail -f` on logs and `rostopic hz` for each camera. Additional shells can attach to the existing allocation using RCIC's `srun --jobid JOB_ID --overlap --pty /bin/bash` route. Do not start another allocation and assume it shares localhost.

After stock flight, axes and image checks pass:

```bash
"$CLOVER_RUN" --cpu bash -c '
  source /work/stack/catkin_ws/devel/setup.bash
  rosrun clover_vla_sim smoke_flight.py
'
```

Record images, metadata, state and actions to `/work/data`. Stop recorders cleanly so bags are finalized. Copy each completed episode or tar shard to `$CLOVER_ROOT/data` immediately. For a finished offline image episode:

```bash
# Only after this episode's writer has closed all files:
tar -C "$CLOVER_JOB_WORK/data" \
  -cf "$CLOVER_ROOT/data/episode_001.tar.partial" episode_001_unreal
mv "$CLOVER_ROOT/data/episode_001.tar.partial" "$CLOVER_ROOT/data/episode_001.tar"
```

Use unique filenames. Exit traps cannot protect against every preemption/node failure; persist completed episodes incrementally. Save useful logs before leaving. Stop only processes you started; Slurm cleans up remaining allocation processes at job end.

Once one episode works, move these commands into an `sbatch` job with explicit resources, per-job directories, cleanup and incremental output persistence. This kit does not implement a multi-episode RL scheduler or deterministic physics-step coordinator.

## 6. Verify and learn the stock Clover simulator

On native Ubuntu, source workspace and Gazebo setup in each terminal. On HPC3, open a CPU container shell with `"$CLOVER_RUN" --cpu bash --noprofile --norc`, then source `/work/stack/catkin_ws/devel/setup.bash` and `/usr/share/gazebo/setup.sh`.

Before the custom launch, validate the original simulator. On a desktop:

```bash
roslaunch clover_simulation simulator.launch
```

For headless HPC3, use the Xvfb/Mesa prefix from section 5 with `clover_simulation simulator.launch gui:=false`. Do not run stock/custom simulators simultaneously on default ports.

In a second shell in the same runtime/allocation:

```bash
rostopic echo -n 1 /mavros/state
rostopic hz /main_camera/image_raw
rostopic echo -n 1 /clock
rosservice call /get_telemetry "{frame_id: 'map'}"
```

Expect MAVROS connected, finite position estimates, a ticking clock and images. Optical flow needs floor texture. ArUco markers do not by themselves enable ArUco localization. On a desktop view images with `rosrun rqt_image_view rqt_image_view`; on HPC3 inspect saved samples or an approved graphical session.

Clover exposes `/navigate`, `/get_telemetry`, `/set_velocity`, `/set_position` and `/land`. A successful `navigate` response means acceptance, not arrival. The demo polls `navigate_target` telemetry, takes off about 1 m, moves forward 1 m, lands and waits for disarm. Keep it in this simulation ROS environment.

For subsequent generic commands, native users retain section 3 variables. In an HPC3 container shell set:

```bash
export CLOVER_KIT=/workspace/kit
export CLOVER_STACK_ROOT=/work/stack
export CLOVER_DATA_ROOT=/work/data
export CLOVER_RENDER_PYTHON=/opt/clover-render-venv/bin/python
```

## 7. Add the forward camera and bracket

The source builder already installs the supplied ROS package. If using an existing Clover workspace instead, copy it in and build as follows. On headless HPC3 use the Xvfb/Mesa launch prefix from section 5; the unprefixed launch below assumes a graphical desktop.

```bash
cp -r "$CLOVER_KIT/clover_vla_sim" "$CLOVER_STACK_ROOT/catkin_ws/src/"
cd "$CLOVER_STACK_ROOT/catkin_ws"
catkin_make -j2
source devel/setup.bash
roslaunch clover_vla_sim simulator.launch front_gazebo:=true
```

The existing downward camera stays present. The custom model adds a fixed L-bracket and a camera whose mechanical +X axis points forward. Its optical frame has +Z forward, +X right and +Y down, as ROS image consumers expect.

| Item | Example value | What to measure on your drone |
|---|---|---|
| Front lens centre from `base_link` | x=0.110, y=0, z=0.025 m | Lens optical centre, not just the board or mounting screws |
| Front mechanical rotation | roll=0, pitch=0, yaw=0 | Actual tilt and roll, including bracket angle |
| Front camera mass | 0.015 kg | Camera and any additional hardware you account for here |
| Bracket mass | 0.012 kg | Printed bracket mass at your material/infill settings |
| Bracket dimensions | 50 × 40 mm base, 30 mm upright, 3 mm plates | Your CAD geometry and mounting offsets |
| Front horizontal field of view | 90° | Calibrated value at the resolution/crop you record |
| Down camera example | x=0.055, y=0, z=-0.03 m, 120° HFOV | Matches the inspected Gazebo Xacro, not necessarily your physical mounting |

**These are editable examples, not measurements of your assembly.** The extra payload is 27 g in the example. The expanded model's total mass is about 0.827 kg with the inspected source and supplied launch configuration; the stock model contains additional component masses. Do not treat the `0.7 kg` body parameter as the complete vehicle mass.

Edit `$CLOVER_STACK_ROOT/catkin_ws/src/clover_vla_sim/config/rig.json`, then regenerate:

```bash
python3 "$CLOVER_STACK_ROOT/catkin_ws/src/clover_vla_sim/scripts/generate_rig.py"
```

Restart the simulator after changing the URDF. Recopy the generated AirSim settings and restart Unreal Play after changing renderer settings. The generator creates a `cad/` sibling of the ROS package for the illustrative bracket.

The `front` settings drive the new Gazebo camera, Unreal camera and TF. The `down` settings drive the Unreal camera and its separate TF; the original downward Gazebo sensor remains defined by Clover's `clover4.xacro` and camera macro. If you change the down-camera measurements, also update that Gazebo definition or a local copy of it to keep them consistent. Regenerating this kit alone does not move the original downward sensor.

The example bracket uses two collision boxes and mass-weighted solid-plate inertia. Its inertia is positive and includes the parallel-axis contribution between the two plates. Real printed infill, holes, fasteners and cables change this. Use measured mass plus CAD or experimentally estimated centre of mass and inertia when dynamics fidelity matters.

The modified launch sets `use_clover_physics:=true`, selecting the source's Clover-like inertial configuration. That source still labels its physics parameters approximate; the extra sensor does not make the simulator a validated digital twin. Compare hover thrust and step responses with real logs before drawing transfer conclusions.

### Use your real 3D-printed bracket model

1. Export the bracket from SolidWorks or your CAD program as STL for Gazebo and FBX/OBJ for Unreal. Establish a documented mount origin and axis convention.
2. Put its Gazebo visual mesh in `clover_vla_sim/meshes/`. In `payload.xacro`, replace the bracket's box **visuals** with a `<mesh filename="package://clover_vla_sim/meshes/bracket.stl" scale="0.001 0.001 0.001"/>` if the STL's numeric units are millimetres. Use scale 1 for metre exports.
3. Keep simple collision boxes or a convex decomposition. A detailed screw-thread mesh is unnecessary for collision detection.
4. Replace bracket mass, centre of mass and full inertia tensor with your measured/CAD values. Put the inertia about the COM in the `<inertial>` frame; do not apply the parallel-axis correction twice.
5. Mount the camera relative to that bracket and ensure the lens centre agrees with `rig.json`. Recheck front-field-of-view obstruction and rotor clearance.

Manual edits to the generated `payload.xacro` are overwritten by `generate_rig.py`; retain a separate measured-model file or extend the generator before using real CAD. The included `.scad` is only an illustrative simulation shape without mounting holes or a verified print fit.

Validate the extra camera:

```bash
rostopic hz /front_camera/image_raw
rostopic echo -n 1 /front_camera/camera_info
rosrun tf tf_echo base_link front_camera_optical
rosrun rqt_image_view rqt_image_view
```

In the viewer, verify that `/front_camera/image_raw` faces horizontally forward and `/main_camera/image_raw` faces down. The forward Gazebo diagnostic camera runs at 10 Hz in this example; it will later be disabled to reduce duplicate rendering load.

## 8. Build a Linux Unreal renderer once

A packaged Linux scene contains its engine runtime, plugin and content. Compute jobs can run it without the editor/source, but authoring/packaging still needs a build machine, disk and toolchain.

Prefer a lab desktop with a larger disk, or the Ubuntu workstation after storage expansion. Building on an HPC3 CPU allocation is possible in principle, but needs a separate UE build image, sufficient scratch, authorized Epic source access and permitted dependency downloads. The included `clover20.def` is **not** that full UE build image; it supplies simulation dependencies and can host a compatible packaged renderer.

1. Link Epic and GitHub accounts following Epic's instructions. Obtain UE4.27.2 source and save its exact revision. A 404 from Epic's private repository is commonly an entitlement/access problem.
2. Check out `4.27.2-release` if that revision is available in your entitled repository; otherwise resolve the intended 4.27.2 revision. Do not silently substitute UE5.
3. On the prepared Linux builder, use the official source build procedure:

```bash
# Large disk and authorized Epic source checkout required.
export CLOVER_ENGINE=/actual/large/volume/UnrealEngine
cd "$CLOVER_ENGINE"
./Setup.sh
./GenerateProjectFiles.sh
make -j4
```

`Setup.sh` downloads substantial dependencies and may need system prerequisites. Limit parallelism to allocated CPU/RAM. HPC3 users cannot satisfy sudo prompts; prepare the build image first. Do not embed Epic credentials in a recipe/archive.

4. Build the matching Colosseum source on that builder:

```bash
export CLOVER_COLOSSEUM=/actual/large/volume/Colosseum
git clone --branch ue4.27 https://github.com/CodexLabsLLC/Colosseum.git "$CLOVER_COLOSSEUM"
git -C "$CLOVER_COLOSSEUM" checkout 9b00dbf66d1979fab5f9900a4a7edb54482e2db4
cd "$CLOVER_COLOSSEUM"
./setup.sh --no-full-poly-car
./build.sh
```

The inspected branch uses Clang 8 and libc++8. Its setup script invokes sudo, so this is an authorized builder procedure, not an unprivileged HPC3 runtime command. For a containerized HPC3 builder, preinstall these dependencies through the administrator and arrange the remaining downloads/build. Preserve compatible compiler/CMake versions.

5. Start with `Unreal/Environments/Blocks`. In a clean checkout, `update_from_git.sh` copies the built plugin into that environment. Inspect it before running it on a modified project because it cleans generated files. Build/open `Blocks.uproject` with the matching `Engine/Binaries/Linux/UE4Editor`.
6. Verify the plugin, simulation game mode and Play startup. Your settings should create `CloverRig`. Capture both images through the Python API before improving visuals.
7. Build a small lab scene with a floor, table, wall and target. Add PBR assets and lighting; duplicate the camera pawn if the Clover body/bracket must appear. Sections 9–10 cover transforms and matching collisions.
8. Package for **Linux**, initially as Development for useful logs. Include the intended map and required AirSim assets. Test the package's cameras: editor success does not establish packaging correctness.

For an existing project, the equivalent packaging command is:

```bash
"$CLOVER_ENGINE/Engine/Build/BatchFiles/RunUAT.sh" BuildCookRun \
  -project=/absolute/path/YourProject.uproject -noP4 -platform=Linux \
  -clientconfig=Development -build -cook -allmaps -stage -pak -archive \
  -archivedirectory=/absolute/path/packaged-output
```

Inspect the output layout and launcher filename. For usual `LinuxNoEditor` output, archive its **contents** so the launcher sits at archive root:

```bash
tar -C /absolute/path/packaged-output/LinuxNoEditor \
  -czf /absolute/path/linux-runtime.tgz .
```

Place it at `$CLOVER_ROOT/renderer/linux-runtime.tgz` on HPC3. Keep engine/plugin versions, source project and applicable asset-license information. An arbitrary prebuilt AirSim scene may use a different plugin/API version.

## 9. Configure both Unreal cameras and visible geometry

After editing the rig:

```bash
python3 "$CLOVER_STACK_ROOT/catkin_ws/src/clover_vla_sim/scripts/generate_rig.py"
```

Pass generated `config/airsim_settings.json` with `-settings=/absolute/path`. This isolates Linux jobs. Native interactive users can alternatively use `~/Documents/AirSim/settings.json`, preserving any existing file first. Restart Play/the package after changes.

The settings create `CloverRig` with `front_center` and `bottom_center`, 320×240 capture, motion blur disabled and no extra subwindows. `ViewMode: NoDisplay` suppresses the main view but retains API capture; use `Fpv` temporarily for preview.

The down camera uses **AirSim pitch −90°** and positive down-coordinate offset. The ROS mechanical transform uses pitch +90° and negative z. Do not directly copy Euler angles between conventions. The bridge also applies extrinsics/FOV at startup; resolution comes from settings. `rpc_port` defaults to 41451 and must match the client.

### Make the bracket and Clover body visible in Unreal

ComputerVision mode's default rig has cameras but no Clover mesh. The bracket geometry in Gazebo is **not automatically imported into Unreal**.

For drone shadows, propeller/body occlusions or bracket visibility:

1. Duplicate the plugin's `BP_ComputerVisionPawn` into your project as `/Game/Clover/BP_CloverCameraRig`.
2. Add the Clover body and your bracket as static-mesh components attached to its root. Keep the inherited camera structure.
3. Set mesh mobility to Movable, turn Simulate Physics off, and set collision to NoCollision. Gazebo continues handling contacts.
4. Align their local origin with `base_link`. Convert a local ROS FLU point `(x,y,z)` in metres to Unreal component coordinates `(100x,-100y,100z)` in centimetres. When importing a mesh, perform the handedness change in the CAD/DCC export/import workflow and verify normals; a negative mesh scale can need correction.
5. Ensure meshes are visible in scene captures and check whether your camera's “owner no see” settings hide them.
6. Add this root entry to the generated settings, and set `PawnPath: CloverVisual` inside `Vehicles.CloverRig`:

```json
"PawnPaths": {
  "CloverVisual": {
    "PawnBP": "Class'/Game/Clover/BP_CloverCameraRig.BP_CloverCameraRig_C'"
  }
}
```

This is an addition to the existing JSON object, not a complete replacement settings file. Preserve this customization if you rerun the generator. The default kit does not contain the manufacturer's Unreal meshes or a complete `.uproject`.

## 10. Build matching worlds and calibrate their coordinates

A realistic Unreal wall that is missing from Gazebo lets the simulated drone fly through a visible obstacle. Conversely, an invisible Gazebo wall causes unexplained collisions. Every object relevant to the task needs a common location and scale, with collision geometry in Gazebo and visual geometry in Unreal.

For a first test, use a floor, a textured wall, a table and a bright target. Put their simple collision versions in a copy of the Clover world, and their detailed visual versions in Unreal. Keep a scene manifest of object names, dimensions and poses. The bridge only synchronizes the drone, not moving objects, doors or animated pedestrians.

The supplied bridge defines Gazebo world as ENU and the camera rig as FLU, and maps it into AirSim NED/FRD:

```text
AirSim position = C × (Gazebo position - Gazebo origin) + AirSim origin
AirSim rotation = C × Gazebo rotation × D
C = [[0,1,0], [1,0,0], [0,0,-1]]
D = diag(1,-1,-1)
```

The quaternion conversion is in `rig_math.py`; it handles roll and pitch as well as yaw. Passing the ROS quaternion through unchanged is wrong. Do not swap axes again when calling AirSim: its API already converts NED metres into Unreal's internal coordinates.

Assuming the chosen origins coincide and the UE PlayerStart/world alignment has zero rotation:

| Gazebo world position, metres | AirSim API position, metres | Unreal editor offset, centimetres |
|---|---|---|
| (0, 0, 0) | (0, 0, 0) | (0, 0, 0) |
| (1, 0, 0) | (0, 1, 0) | (0, 100, 0) |
| (0, 1, 0) | (1, 0, 0) | (100, 0, 0) |
| (0, 0, 1) | (0, 0, -1) | (0, 0, 100) |
| (2, 1, 0.5) | (1, 2, -0.5) | (100, 200, 50) |

A Gazebo drone with zero yaw looks along world +X, which becomes AirSim +Y. Its AirSim yaw is therefore +90°. This intentional world mapping explains why the bridge must also rotate the drone.

The two origin vectors in `rig.json` let you correct a translation offset. The reference bridge has no additional configurable world yaw rotation: align the worlds to this convention or explicitly extend and test the transform. Do not silently compensate by rotating only the camera.

Use the supplied custom launch's `world` argument:

```bash
roslaunch clover_vla_sim simulator.launch world:=/home/YOUR_LINUX_USER/worlds/lab.world
```

Preserve Clover's documented `max_step_size=0.004` and `real_time_update_rate=250` physics configuration. Change scene contents rather than those physics parameters during initial setup.

The custom renderer TF is intentionally separate from Clover's `main_camera_optical`. In the inspected source, the simulated camera mount and Clover's hardware-oriented static camera transform use different offsets. The kit gives the Unreal down camera its own correct `vla_down_camera_optical` frame. If you later feed Unreal images into optical flow/ArUco, reconcile the physical and simulated transforms and remove duplicate TF publishers first.

## 11. Check Python and localhost connectivity

Native scripts create the Python 3.8 bridge venv. The SIF uses `/opt/clover-render-venv`. Its client matches the pinned plugin. Keep the VLA's Python/CUDA stack separate from Noetic.

With Unreal running and the ROS workspace sourced:

```bash
"$CLOVER_RENDER_PYTHON" - <<'CHECK'
import rospy, cv_bridge, airsim
client = airsim.VehicleClient(ip='127.0.0.1', port=41451, timeout_value=10)
assert client.ping()
assert 'CloverRig' in client.listVehicles()
req = [airsim.ImageRequest(name, airsim.ImageType.Scene, False, True)
       for name in ('front_center', 'bottom_center')]
for image in client.simGetImages(req, vehicle_name='CloverRig'):
    print(image.width, image.height, len(image.image_data_uint8), image.message)
    assert image.width > 0 and image.height > 0 and image.image_data_uint8
CHECK
```

Expect two non-empty images at the configured size. Inspect their content too: black/incorrect images can pass a length check. Use `ss -ltn` and renderer logs for connection failures. Default RPC binds to 127.0.0.1; same-node operation requires no public endpoint.

## 12. Run the native combined simulator

HPC3 users already have component commands in section 5. Native users use terminals with the workspace/Gazebo environment sourced.

Terminal 1:

```bash
roslaunch clover_vla_sim simulator.launch gui:=false front_gazebo:=false
```

Start the matching Unreal level in Play, or a Linux package using `-settings=/absolute/path/to/airsim_settings.json`. Confirm its intended GPU in the Vulkan log. Begin with a visible window if useful, then use `-RenderOffScreen -vulkan` for recording.

Terminal 2:

```bash
roslaunch clover_vla_sim renderer.launch \
  python:="$CLOVER_RENDER_PYTHON" host:=127.0.0.1 port:=41451 hz:=5
```

Terminal 3:

```bash
rostopic hz /vla/front/image_raw
rostopic hz /vla/down/image_raw
rostopic echo -n 1 /vla/render/meta
rosrun rqt_image_view rqt_image_view
```

`/main_camera/image_raw` stays in Gazebo for optical flow; both `/vla/...` views come from Unreal. Turning off `front_gazebo` removes duplicate rendering but preserves payload geometry, mass/inertia and transforms. After validation, run `rosrun clover_vla_sim smoke_flight.py` in a simulation terminal.

## 13. Validate before collecting training data

Do these in a disposable simulation episode with no flight policy active:

1. **Axes:** a +X Gazebo translation must move along +Y in AirSim; a +Z translation must rise in Unreal. A +90° Gazebo yaw must rotate the view consistently with the coordinate table.
2. **View orientation:** place a coloured labelled object directly ahead. It should appear near the forward image centre. Place a marked tile below the vehicle and verify the down view's top/left orientation. Check red/blue channels with a colour chart.
3. **Mounts:** confirm the front lens location and downward view match your real frames, including image roll. Verify camera response poses against the requested extrinsics. The live bridge rejects discrepancies over 2 cm or 1°.
4. **Collisions:** move toward an obstacle slowly. Gazebo must block the same geometry you see in Unreal. Check floor height and clearances with known dimensions.
5. **Dynamics:** compare payload/no-payload hover thrust, settling time and angular response. A visually correct bracket alone does not validate dynamics.
6. **Timing:** inspect `/vla/render/meta`: source interval, RPC wall time, image timestamps and observation age. Repeat under normal load, including the policy connection.

You can use Gazebo's GUI move tools or `/gazebo/set_model_state` for static axis checks. Reset/restart afterward: teleporting a live vehicle can confuse its estimator and is not a valid flight demonstration.

The bridge publishes ideal pinhole CameraInfo. Its principal-point convention and zero distortion are an initial approximation; calibrate/check rendered images if you will use them for quantitative geometric perception. The physical camera's lens distortion, cropping, rolling shutter and exposure are not automatically reproduced.

## 14. Performance on RTX 2080s and HPC3

These are starting settings, not measured throughput guarantees:

| Item | Initial setting | Increase after measuring |
|---|---|---|
| Cameras | Two 320×240 views | 640×480 or model-required crop |
| Capture request | 5 pairs per wall-clock second | 10, then 20 if latency permits |
| World | One room, useful texture/objects | Geometry/material/weather variation |
| Lighting | Static/baked, realistic materials | Dynamic lighting where useful |
| Effects | Ray tracing off, motion blur off | Add only with data benefit |
| GPU | One renderer on one allocated card | Independent renderer workers |
| Gazebo | GUI/diagnostic front render off | GPU OpenGL if CPU camera too slow |
| Policy | Separate process/environment | Co-locate if memory/latency permit |

Use the Vulkan path supported by the UE4.27 Linux build. Inspect allocated GPU utilization/memory with `nvidia-smi`. `-graphicsadapter=N` selects a Vulkan adapter in compatible UE builds, but confirm in logs; CUDA numbering is not a substitute. Exposing several GPUs does not enable automatic multi-GPU rendering.

For teleported offline capture, disable temporal antialiasing or try FXAA to reduce history artifacts. Reduce texture size before adding ray tracing. Correct camera pose/projection matters more for the initial VLA experiment than expensive effects.

For slower physics, Clover documents `PX4_SIM_SPEED_FACTOR`:

```bash
PX4_SIM_SPEED_FACTOR=0.5 roslaunch clover_vla_sim simulator.launch \
  gui:=false front_gazebo:=false
```

This is an experiment, not synchronization. Measure clock, real-time factor, PX4 health and observation age. Keep control/episode timing in simulation time.

## 15. Two rendering workflows

### A. Live closed-loop prototyping

Use `renderer_bridge.py`. It samples `clover::base_link`, sends that pose to the camera rig and fetches both cameras in one image request. It uses PNG decoding to avoid raw buffer channel-order/flip assumptions, then publishes RGB images.

Both images and the sampled ground-truth pose have a shared source stamp. However, Gazebo's `GetLinkState` response has no header. The bridge labels the stamp as the midpoint of the ROS times immediately before/after the service request and records that interval. This is approximate association, not exact exposure synchronization. The renderer's own timestamps are logged separately and are not assumed to share the ROS clock.

Gazebo continues advancing while Unreal renders. Therefore an image may represent an earlier simulated pose by the time it reaches your policy. A queue size of one limits backlog but does not remove this latency. Set an observation-age limit in your policy adapter and hold/stop when images or actions are stale.

`hz:=20` is only a requested maximum wall-clock capture rate. It does not ensure 20 fresh frames per simulation second. Measure accepted samples and timestamps; do not fabricate missing frames by restamping duplicates.

### B. Offline rerendering on a GPU allocation

Record the flight in Gazebo first, with Unreal closed:

```bash
mkdir -p "$CLOVER_DATA_ROOT"
rosbag record -O "$CLOVER_DATA_ROOT/episode_001.bag" \
  /clock /gazebo/link_states /mavros/local_position/pose \
  /mavros/local_position/velocity_local /mavros/imu/data /mavros/state \
  /main_camera/image_raw /main_camera/camera_info /tf /tf_static /vla/action_log
```

Run the simulation demonstration or your expert controller. Stop the bag after landing. Export the pose trace in a sourced ROS terminal:

```bash
python3 "$CLOVER_STACK_ROOT/catkin_ws/src/clover_vla_sim/scripts/export_bag_poses.py" \
  "$CLOVER_DATA_ROOT/episode_001.bag" "$CLOVER_DATA_ROOT/episode_001_poses.jsonl" --hz 20
```

Then close Gazebo, start the corresponding **static** Unreal scene and render the saved poses:

```bash
"$CLOVER_RENDER_PYTHON" "$CLOVER_STACK_ROOT/catkin_ws/src/clover_vla_sim/scripts/offline_render.py" \
  "$CLOVER_DATA_ROOT/episode_001_poses.jsonl" "$CLOVER_DATA_ROOT/episode_001_unreal" \
  --host 127.0.0.1
```

The output contains `front/`, `down/` and `frames.jsonl`. The renderer discards a warm-up capture after each teleport. It may take much longer than the original flight; that's acceptable for offline image generation. The export samples recorded poses approximately at the requested rate and retains their actual times. It does not interpolate or invent exactly 20 Hz poses. Headerless link-state bag receive times remain an approximation.

This workflow is useful for turning the same trajectories into multiple lighting/material variants. It does **not** evaluate how a new VLA would act in those new views. Moving objects, animated lighting and time-varying weather require recording and replaying their states too; the supplied offline script assumes a static scene.

For rigorous synchronous 20 Hz closed-loop experiments, implement and validate an explicit step/hold/capture/action scheduler or a Gazebo plugin that publishes a timestamped state at the exact physics update. Gazebo's AirSim-independent clock, PX4 lockstep and offboard timeouts all need to be handled. Calling `simPause` on AirSim alone cannot pause Gazebo. That deterministic scheduler is not implemented in this reference kit.

## 16. Connect your VLA pipeline

Use these ROS streams:

| Stream | Role |
|---|---|
| `/vla/front/image_raw`, `/vla/front/camera_info` | Unreal forward observation |
| `/vla/down/image_raw`, `/vla/down/camera_info` | Unreal downward observation |
| `/mavros/local_position/pose`, `/mavros/imu/data` | Estimated/physical-like state if your model expects it |
| `/vla/render/source_pose`, `/vla/render/source_twist` | Render-associated simulation ground truth, for labels/evaluation |
| `/vla/render/meta` | Sequence, timing uncertainty, image poses and latency |
| `/vla/action_log` | Demo service commands; your policy controller must log its own executed actions |

Send front and down images in a consistent named order, with your prompt and whatever state your trained policy actually consumes. Preserve camera tokens separately in your model's expected input adapter; do not accidentally replace its two image inputs with a side-by-side collage unless that is how it was trained.

Run the policy in a separate environment from ROS. OpenPI's standard stack documents more than 8 GB GPU memory for inference, more than 22.5 GB for LoRA and more than 70 GB for full tuning. An RTX 2080 has 8 GB; multiple cards do not automatically form one larger GPU. Quantization, offloading and explicit sharding are separate implementation work. A suitable allocated HPC3 GPU can run the model, but budget model memory/latency separately from rendering and verify that your framework supports that GPU generation. Start with renderer-only testing, then add policy inference on separately allocated resources or with an explicitly measured shared-GPU memory budget.

Use Clover's `/set_velocity` or `/set_position` services, or your already-defined action adapter, to execute model outputs. Match your dataset's action definition exactly: frame, units, timestep, normalization and action chunk semantics. For body-frame ROS commands, forward is +X, left is +Y and up is +Z. Do not pass raw NED actions into a ROS FLU service.

An action chunk should be executed by an independent timed controller while PX4 continues stabilizing the drone. A camera RPC should not block that controller. Include action limits, observation age checks and a command-age timeout in this simulation adapter. The bridge intentionally sends no flight commands; the kit does not include a trained policy or its model-specific action adapter.

Your current drone logging targets 20 Hz. Preserve that temporal meaning in new data: record actual intervals, align labels to the pose that generated each image, and distinguish intended from actually executed commands. Slower offline rendering can preserve a recorded trajectory's timing metadata; a slow live bridge cannot manufacture missing observations.

Ground truth for rendering and evaluation is privileged information. Keep it separate from the estimated state supplied to the policy unless your research explicitly studies privileged-state policies. Also report that the initial configuration uses Gazebo images for optical-flow localization while the VLA sees Unreal images. That is a useful development configuration but not an end-to-end test of Unreal-based visual odometry.

For live recording, add the four VLA image/info topics and the three render metadata/state topics to the bag command above. RGB storage is significant: two uncompressed 320×240 RGB streams at 20 Hz are about **9.2 MB/s** before ROS/bag overhead. At 640×480 this is about **36.9 MB/s**. Keep episode boundaries and compress/archive completed episodes appropriately.

## 17. Troubleshooting

| Symptom | Check |
|---|---|
| Quota exceeded despite free space in `df` | Check personal byte/chunk quotas; archive small files |
| Downloads/builds fill home | Place images/cache on a larger disk or `/pub`; temporary files on job scratch |
| sudo/fakeroot denied on HPC3 | Use RCIC-built SIF or authorized external builder |
| CUDA works but Vulkan fails | Allocated GPU, NVIDIA ICD and matching graphics libraries |
| Unreal uses an unallocated GPU | Stop it; fix Vulkan adapter selection/isolation |
| Gazebo camera black with GUI off | Camera still needs OpenGL; test Xvfb/Mesa or approved hardware X |
| PX4/catkin tries writing into SIF | Restore compiled stack into writable `/work/stack` |
| Compilation killed | RAM allocation and build parallelism |
| Empy template errors | Pinned Empy 3.3.4 build environment |
| MAVLink headers missing | PX4 version, initial MAVLink target and VM-builder symlink |
| Port occupied | Full ROS/Gazebo/PX4/RPC port set; do not connect to another job |
| Vehicle will not arm | Actual PX4 estimator/preflight messages, textures/sensors/finite pose |
| No diagnostic forward topic | `front_gazebo:=true` and a subscriber |
| No Unreal images | Map/game mode/plugin, settings path, RPC port and camera names |
| Camera-pose mismatch | Spawn origin, pawn root, gimbal settings and extrinsics |
| Forward view rotated 90° | Intentional ENU→NED world mapping |
| Down camera points upward | Pitch signs and mechanical versus optical frames |
| Visible obstacle has no collision | Add matched Gazebo collision geometry |
| GPU memory exhausted | Reduce textures/resolution, separate policy; cards do not pool automatically |
| Images lag | Metadata age; reduce load, slow physics or use offline augmentation |
| Free allocation ends abruptly | Resume persisted episodes; use allocated jobs for production |

## 18. Recommended progression

1. Check HPC3 quota, available GPU partitions and SIF build route. Keep the 5.8 GB workstation as SSH/editor client until storage expands.
2. Validate Vulkan and a packaged two-camera capture on an allocated rendering GPU.
3. Build/archive Clover/PX4; verify the stock simulator and short flight.
4. Add the forward camera/bracket and replace example calibration/dimensions.
5. Match a simple collision/visual world; verify axes, scale and origin.
6. Record a short expert trajectory, rerender offline, and persist a complete episode.
7. Run live capture at 5 Hz; measure timestamps/latency before increasing rate.
8. Connect the model-specific action adapter and evaluate closed-loop behavior.
9. Add scene variation and parallel workers after one reproducible episode works.

HPC3 is useful for offline rerendering, dataset conversion and model training. It can also host live simulation when graphics support is validated. It is not a permanently available workstation: allocations expire, free jobs can be preempted, and scene authoring is easier on a desktop with enough disk.

## 19. Files, sources and validation

| File/directory | Purpose |
|---|---|
| `clover_vla_sim/config/rig.json` | Shared camera geometry, payload and render settings |
| `clover_vla_sim/urdf/` | Clover wrapper, generated forward camera/bracket |
| `clover_vla_sim/launch/` | Simulator and configurable renderer bridge |
| `clover_vla_sim/scripts/` | Generator, TF, bridge, smoke flight, offline replay |
| `cad/example_bracket.scad` | Illustrative solid; add actual holes/clearances before fabrication |
| `linux/install_dependencies.sh` | Ubuntu system prerequisites; administrator/builder step |
| `linux/install_bridge.sh` | Matching Python client and virtualenv |
| `linux/build_clover.sh` | User-space source build at an explicit writable path |
| `hpc3/clover20.def` | Dependency image recipe for an authorized builder |
| `hpc3/in_container.sh` | CPU/GPU entry within an existing allocation |
| `hpc3/check_ports.py` | Best-effort default-port conflict check |
| `hpc3/RCIC_build_request.md` | Draft image/graphics request, not sent |
| `tests/test_frames.py` | Coordinate/inertia checks |

These presets, scripts and architecture are engineering recommendations, not an upstream-supported Clover/Unreal product.

Validation for this revision: Python 3.8 syntax checks, shell parsing, JSON/XML parsing, generator consistency and existing coordinate/inertia tests. The camera Xacro was previously expanded against the pinned Clover source with the diagnostic sensor on and off; its geometry is unchanged here. No SIF build, Gazebo/PX4 flight, Unreal build, HPC3 allocation or frame-rate benchmark has been run by the guide author. Perform the staged runtime checks before collecting research data.

Primary references checked 30 November 2026:

- [RCIC software and host OS](https://rcic.uci.edu/software/software.html)
- [RCIC interactive jobs, scratch and attachment](https://rcic.uci.edu/slurm/jobs.html)
- [RCIC GPU partitions/accounts](https://rcic.uci.edu/slurm/slurm.html)
- [RCIC DFS quotas and small files](https://rcic.uci.edu/storage/dfs.html)
- [RCIC user software and container recipes](https://rcic.uci.edu/software/user-installed.html)
- [SingularityCE GPU support](https://docs.sylabs.io/guides/3.11/user-guide/gpu.html)
- [Singularity bind paths](https://docs.sylabs.io/guides/3.11/user-guide/bind_paths_and_mounts.html)
- [Clover native setup](https://copterexpress.github.io/clover-vuepress/en/simulation_native.html)
- [Clover VM build procedure](https://github.com/CopterExpress/clover_vm/blob/master/scripts/install_software.sh)
- [Clover simulator usage](https://copterexpress.github.io/clover-vuepress/en/simulation_usage.html)
- [Pinned Clover source](https://github.com/CopterExpress/clover/tree/dd9de11593f9ad23969cdd1315ee88b3520ec0b5)
- [Pinned Colosseum source](https://github.com/CodexLabsLLC/Colosseum/tree/9b00dbf66d1979fab5f9900a4a7edb54482e2db4)
- [Colosseum settings-loading source](https://github.com/CodexLabsLLC/Colosseum/blob/9b00dbf66d1979fab5f9900a4a7edb54482e2db4/Unreal/Plugins/AirSim/Source/SimHUD/SimHUD.cpp)
- [Epic UE4.27 Linux build and storage](https://dev.epicgames.com/documentation/en-us/unreal-engine/linux-quick-start?application_version=4.27)
- [AirSim Linux build](https://microsoft.github.io/AirSim/build_linux/)
- [AirSim custom environments](https://microsoft.github.io/AirSim/unreal_custenv/)
- [AirSim coordinate/API conventions](https://microsoft.github.io/AirSim/apis/)
- [AirSim settings](https://microsoft.github.io/AirSim/settings/)
- [Clover flight API](https://clover.klever-doc.tech/en/simple_offboard.html)
- [OpenPI hardware and remote inference](https://github.com/Physical-Intelligence/openpi)
