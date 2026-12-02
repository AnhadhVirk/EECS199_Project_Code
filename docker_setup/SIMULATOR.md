# Clover 4: Docker and RunPod

This package adds a Dockerfile and a single-service docker-compose.yml to your existing dual-camera starter kit. It builds Ubuntu 20.04, ROS Noetic, Gazebo Classic 11, PX4 v1.13.3, the pinned Clover revision, and the matching Colosseum Python client. It includes startup scripts, SSH key access, process supervision and persistent workspace configuration.

**Status:** shell syntax, YAML/XML structure and the inherited coordinate tests were checked. Docker is unavailable in the authoring environment: this image has NOT been built, and neither GPU rendering nor simulated flight has been tested here. The legacy package repositories/builds can need repairs. Preserve errors and fix their cause; do not bypass package signature checks. This is an adaptation of the existing reference kit, not a certified simulator image.

Unreal Engine, a packaged Colosseum environment, proprietary assets, model weights and a VLA action adapter are NOT included. Supply a Linux UE4.27.2 scene built with Colosseum revision `9b00dbf66d1979fab5f9900a4a7edb54482e2db4` (ue4.27). Retain the original guide's camera calibration, matched-world geometry and timestamp validation steps. The illustrative bracket still needs your actual dimensions.

## 1. Where each file runs

- Dockerfile: build on a Linux/amd64 Docker builder with sufficient storage. Docker Desktop with Linux containers on Windows can build it; a GPU is not required to compile these dependencies.
- docker-compose.yml: run on a Linux NVIDIA host with Docker Compose V2 and NVIDIA Container Toolkit configured. It reserves one GPU and exposes SSH on localhost only. This is not a tested Windows GPU graphics deployment. Your Intel Arc laptop can edit/build/SSH; it cannot satisfy this NVIDIA runtime configuration.
- RunPod: publish the built image to a registry and deploy that image directly as an NVIDIA GPU Pod. Do not run Compose or a second Docker daemon inside the Pod. Configure the volume, environment and ports in RunPod instead.

The image uses root for initialization and SSH, then supervisord runs all simulator processes as `clover` (UID 1000). Unreal must not run as root. No privileged container, host networking or Docker socket is needed.

## 2. Build the image

Extract this ZIP and open a terminal in its directory (next to Dockerfile). The bundled `kit/` is required build context. Start with two build jobs; allow ample disk for sources, build intermediates, image layers and caches. The earlier 5.8 GB workstation is unsuitable for this build.

```bash
cp .env.example .env
# Edit .env; PUBLIC_KEY should contain your public SSH key as one line.
docker compose build --progress plain
```

Alternatively, build without Compose or an NVIDIA runtime:

```bash
docker build --platform linux/amd64 --build-arg CLOVER_BUILD_JOBS=2 -t clover-sim:v1 .
```

Clover builds into `/opt/clover/stack`, outside the persistent volume. Do not relocate that tree: catkin/PX4 contain absolute paths. Its runtime is writable by clover. Package versions and fetched supporting repository revisions are recorded at `/opt/clover/stack/build-manifest.txt`. Main revisions are pinned, but apt packages and some supporting repositories are not fully locked. Archive a successful image by digest for reproducibility.

## 3. Local Linux NVIDIA host

Leave CLOVER_MODE=dev for the first launch:

```bash
docker compose up -d
docker compose exec clover nvidia-smi
docker compose exec --user clover clover vulkaninfo --summary
```

`nvidia-smi` checks driver visibility; verify Vulkan enumerates the allocated NVIDIA GPU and later actually returns images. Host NVIDIA graphics libraries and ICDs must be exposed by the runtime. Do not install a host kernel driver in this container. The Xvfb/Mesa path applies only to Gazebo; Unreal uses hardware Vulkan. Gazebo software-rendering performance must be measured.

Copy your packaged Linux scene (the directory containing its launcher and Engine/project subdirectories):

```bash
docker compose cp ./LinuxNoEditor/. clover:/workspace/renderer/
docker compose exec clover chown -R clover:clover /workspace/renderer
```

Ensure the package's native binaries are executable; Windows ZIP extraction may lose executable permissions. Set `CLOVER_RENDER_EXE` in .env to the actual absolute launcher path, and `CLOVER_UE_ADAPTER` to the Vulkan adapter index verified for the selected GPU. Default is `/workspace/renderer/Blocks.sh` and adapter 0.

Start with `CLOVER_MODE=physics`, run `docker compose up -d`, and verify stock simulator operation. Then set `CLOVER_MODE=all` and run `docker compose up -d` again. Each mode change recreates the service while preserving the named volume.

```bash
docker compose exec clover supervisorctl -c /etc/supervisor/clover.conf status
docker compose exec clover tail -n 80 /workspace/logs/unreal.log
docker compose exec --user clover clover bash -lc 'source /opt/clover/stack/catkin_ws/devel/setup.bash; rostopic list'
```

Unreal starts offscreen with rendering enabled; never add `-nullrhi`. Bridge startup waits for Gazebo's state service and an AirSim RPC ping, then runs at 5 Hz. This is readiness for connection, not verification of valid synchronized images. Inspect `/vla/render/meta`, camera images and camera rate before flight or collection. Use the original guide for axis/world alignment and smoke-flight checks.

The default Unreal settings copy is `/workspace/config/airsim_settings.json`. Keep it in ComputerVision mode, using local RPC port 41451. Camera/rig changes must remain consistent with the kit's rig.json; rebuild the image after editing the kit so its installed bridge and generated geometry agree. The Gazebo world and Unreal scene must match; pose synchronization does not create matching obstacles. The stock Gazebo down camera remains enabled for optical flow, while the VLA uses Unreal images.

SSH from the host (if PUBLIC_KEY is set):

```bash
ssh -p 2222 clover@127.0.0.1
```

Use `/workspace/data` for finalized episodes and `/workspace/logs` for diagnostics. `docker compose down` preserves the volume; `docker compose down -v` deletes it. Back up irreplaceable data. `/opt` and manual package edits in the container are not persistent.

## 4. Publish to a registry

Create a repository in your chosen registry, then replace YOUR_USER below:

```bash
docker login
docker tag clover-sim:v1 YOUR_USER/clover-sim:v1
docker push YOUR_USER/clover-sim:v1
```

Use private registry credentials if the repository is private. The bundled image does not contain Unreal; only add engine/assets to a distributed image when your applicable licenses allow it.

## 5. RunPod template

Use Templates → New Template and configure:

| Setting | Value |
| --- | --- |
| Container image | YOUR_USER/clover-sim:v1 |
| Compute | NVIDIA GPU; begin with one RTX 4090 or L40S |
| Start command | Leave blank for `dev`, or `physics` / `all` as CMD overrides; preserve ENTRYPOINT |
| TCP port | 22 |
| HTTP ports | None required; this image does not run Jupyter |
| Persistent mount | Attach a network volume at `/workspace` |
| NVIDIA_DRIVER_CAPABILITIES | compute,utility,graphics,display |
| PUBLIC_KEY | Your public SSH key, one line |
| CLOVER_RENDER_EXE | /workspace/renderer/Blocks.sh, adjusted to your package |
| CLOVER_UE_ADAPTER | Verified Vulkan adapter index, initially 0 for one exposed GPU |
| CLOVER_RENDER_HZ | 5 |

Size the container disk to accommodate the unpacked image plus writable build/runtime overhead; inspect `docker image inspect clover-sim:v1 --format '{{.Size}}'` and allow headroom. Size the network volume for the packaged scene, caches and datasets. Source-build development can need 200–300 GB; a packaged runtime may need much less. GPU/RAM needs depend on scene and policy. Model training is not configured here.

Deploy first in `dev`. Use the RunPod connection panel's **direct TCP** address and mapped port with username `clover` (this image disables root SSH). Upload the scene over SCP/SFTP to `/workspace/renderer`, which is owned by clover:

```bash
# Replace HOST and PORT with the actual direct TCP values.
ssh -p PORT clover@HOST
scp -P PORT -r ./LinuxNoEditor/. clover@HOST:/workspace/renderer/
```

If the template injects PUBLIC_KEY automatically, verify that it contains your expected key. No password login is enabled. The provider web terminal may be used for root diagnostics; it is not a GUI desktop. Never paste a private SSH key into an environment variable.

Run `nvidia-smi` and `vulkaninfo --summary` inside the Pod, then launch the modes via its CMD setting, or from a root provider terminal start services in the existing dev container:

```bash
supervisorctl -c /etc/supervisor/clover.conf start physics
supervisorctl -c /etc/supervisor/clover.conf start renderer
supervisorctl -c /etc/supervisor/clover.conf start bridge
```

Changing template environment variables may require Pod recreation: persistent data must already be on the network volume. The network volume survives independently; the container filesystem does not. Keep all ROS/PX4/Gazebo/AirSim traffic local. Do not expose their control ports. RunPod public forwarding does not provide UDP. Remote desktop/Pixel Streaming is not included.

Simulator services do not automatically restart after crashes; inspect supervisor status and logs. Supervision/SSH staying alive does not prove the simulator is healthy. Stop with `supervisorctl ... stop bridge renderer physics` before finalizing a session. There is no automatic recording or arming, and no policy is launched. No 20 Hz performance claim is made.

## 6. Changes to the supplied kit

Dependency/build scripts are carried over unchanged. The installed renderer launch adds `required="true"` so bridge node failure is visible as a launch-process failure. Docker wrapper scripts implement key-only SSH, user privilege dropping, readiness waits, service shutdown and local networking. The original HPC3 helper files remain in `kit/` for reference; they are not used by the image.

## Sources

- https://docs.runpod.io/pods/templates/create-custom-template
- https://docs.runpod.io/pods/templates/manage-templates
- https://docs.runpod.io/pods/storage/types
- https://docs.runpod.io/pods/configuration/expose-ports
- https://docs.docker.com/compose/how-tos/gpu-support/
- https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/docker-specialized.html
- Original guide and starter kit, revision 30 November 2026.
