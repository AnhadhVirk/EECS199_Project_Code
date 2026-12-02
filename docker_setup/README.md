# Clover + pi0.5 + UAVFlow++ prerequisite kit (v2)

Build and publish **Linux AMD64 images from Windows PowerShell**. Windows remains your host OS; Docker Desktop supplies a Linux kernel through its WSL2 or Hyper-V backend. These are not Windows-container images, and ROS/JAX are not installed directly into Windows. Your AMD64 CPU (Intel or AMD x86-64) can build them without an NVIDIA GPU. Run simulation/training on a suitable Linux NVIDIA machine or RunPod.

## Contents and scope

| Image tag suffix | Dockerfile | Purpose |
| --- | --- | --- |
| `-sim` | Dockerfile | Original Ubuntu 20.04 Clover/PX4/Gazebo + Colosseum bridge |
| `-train` | Dockerfile.train | Ubuntu 22.04, Python 3.11, locked OpenPI/JAX CUDA dependencies for pi0.5 full and LoRA fine-tuning; also upstream patched PyTorch |
| `-tgrpo` | Dockerfile.tgrpo | UAVFlow++ prerequisite development image: FlowVLA in Python 3.12 and UAV-Flow-Eval training-environment services in a separate Python 3.11 venv |

**The TGRPO image is not a complete RL trainer.** At the pinned source revision, UAV-Flow-Eval explicitly states that the RL algorithm is supplied separately. The public tree includes FlowVLA training/inference, RL environment services and references to TGRPO-trained weights. Installing these dependencies does not implement TGRPO updates for pi0.5. No generic text-LLM GRPO trainer is substituted. See TGRPO.md for exact remaining work.

The separation is intentional: ROS Noetic uses an older environment, OpenPI pins Transformers 4.53.2, and FlowVLA pins Transformers 5.3.0. They cannot safely share one Python environment.

## Windows build and publish

1. Install Docker Desktop for Windows x86_64. Enable its Linux-container backend (WSL2 is the usual choice; Hyper-V is another supported route where available). Enable CPU virtualization if requested. No dual boot or interactive Ubuntu terminal is required.
2. Extract the ZIP, for example to `C:\projects\Clover4_RunPod_Docker`. Open PowerShell in that directory. Keep the bundled `kit`, `scripts`, `training` and `windows` directories together.
3. Allow ample disk in Docker Desktop's actual disk-image location, not only the Windows project folder. The three images, build caches and legacy simulator compilation can occupy many tens of GB. Start with 150–250 GB available for image builds; Unreal source builds and datasets need extra. This is an estimate, not a measured build size. Use two Clover build jobs initially.
4. Check prerequisites, log in to Docker Hub, then build and publish. Replace `YOUR_USER` with your lowercase Docker Hub namespace. Create the `clover-suite` repository with your chosen visibility first.

```powershell
.\windows\Check-Prerequisites.ps1
docker login
.\windows\Build-Publish.ps1 -Repository YOUR_USER/clover-suite -Tag v2 -Target all -Push
```

This produces:

```text
YOUR_USER/clover-suite:v2-sim
YOUR_USER/clover-suite:v2-train
YOUR_USER/clover-suite:v2-tgrpo
```

To build only the OpenPI image and keep it locally:

```powershell
.\windows\Build-Publish.ps1 -Repository YOUR_USER/clover-suite -Tag v2 -Target train
```

Omitting `-Push` uses `--load`; adding it uses `--push`. The script checks every Docker exit code and stops on failure. It never embeds registry passwords or private keys. Authenticate to GHCR with `docker login ghcr.io` if using a `ghcr.io/owner/repository` name instead. Builds use `--platform linux/amd64` explicitly.

If local policy blocks downloaded scripts, inspect them and use `Unblock-File` for these files. On a personally managed machine, a process-only `Set-ExecutionPolicy -Scope Process Bypass` is an optional workaround; comply with managed-device policy. Do not make a permanent machine-wide change just for this kit.

The `.gitattributes` file preserves Unix line endings for scripts; Docker build steps also normalize shell CRLF. No Git Bash or Linux shell is required on the Windows host.

### Compose alternative (also PowerShell)

```powershell
$env:IMAGE_REPO = 'YOUR_USER/clover-suite'
$env:IMAGE_TAG = 'v2'
docker compose -f compose.build.yml build train
docker compose -f compose.build.yml push train
# Use build/push without 'train' to process all three images.
```

`compose.build.yml` has no GPU reservation and is for building/pushing. Do not run `up` on it. `docker-compose.yml` is the original simulator runtime configuration; `compose.training.yml` is for GPU runtime on Linux. Building on your Intel Arc laptop is supported by design; local CUDA training on that GPU is not.

## RunPod deployment

Deploy each published image directly as its own GPU Pod. Do not run Docker Compose inside RunPod. Keep ENTRYPOINT and default CMD unchanged initially. Attach a persistent network volume at `/workspace`, and add your **public** SSH key as `PUBLIC_KEY`. Expose TCP 22. Use direct TCP connection details with username `clover` for `-sim` or `trainer` for the training images. There is no Jupyter server.

| Image | Initial use | Suggested starting hardware |
| --- | --- | --- |
| sim | Graphics probe, then packaged scene | RTX 4090/L40S; enough CPU for Gazebo |
| train: LoRA | JAX adapter tuning | Dedicated 48 GB GPU gives headroom; upstream reports >22.5 GB as a baseline |
| train: full | Full pi0.5 fine-tuning | A100/H100 80 GB baseline; upstream reports >70 GB; dataset/batch can need more |
| tgrpo | FlowVLA/dev or evaluation services | Size after rollout count/model selection; a graphics-capable GPU is required for UE rendering |

Do not assume an A100/H100 training Pod is a suitable Unreal rendering host. Do not budget a 24 GB card to simultaneously render and LoRA-train based on a 22.5 GB training-only estimate. Multi-GPU JAX FSDP is single-node; `--fsdp-devices` must match allocated devices and compatible batch divisibility. No automatic multi-node training is configured.

The images declare needed NVIDIA capabilities; preserve these at Pod creation. For sim/tgrpo rendering use `compute,utility,graphics,display`; for train use `compute,utility`. Validate graphics separately from CUDA. Training image CUDA toolkit is 12.6; actual Python wheel requirements also depend on the locked packages. Use a host driver compatible with all installed CUDA libraries and check both JAX and Torch. Do not install a kernel NVIDIA driver inside a container.

Data, checkpoints and cache live under `/workspace`; installed code/environments live under `/opt`. Rebuild/publish configuration code changes or copy them into persistent storage and explicitly restore them. Container filesystem edits are not preserved by terminating a Pod.

## pi0.5 full and LoRA fine-tuning

The image uses upstream OpenPI commit `215abfb217dbac7d5f1273282331b9b1866c0479` and its `uv.lock` with `uv sync --frozen`. JAX/Flax/Optax, CUDA plugins, Torch, LeRobot, checkpointing, video/data and experiment tools are installed through that lock. Python is installed in `/opt/python` so the ordinary runtime user can access it. PyTorch Transformers patches are applied in copy mode, but **LoRA uses JAX**, because upstream PyTorch LoRA is unsupported at this revision.

Inside the training Pod (Linux shell):

```bash
cd /opt/openpi
/opt/openpi/.venv/bin/python /opt/training/check_gpu.py
```

Before real drone training, create and register your dataset-specific OpenPI TrainConfig in `src/openpi/training/config.py`. Use `pi05=True`, the correct action/state definitions, camera transforms, prompt mapping and weight loader. Set its `assets_base_dir` to `/workspace/assets`. Bake the config into your image for reproducibility, or keep a persistent copy of your edited config and restore it after deployment. The helper below accepts an **existing registered config**; it does not invent a Clover dataset adapter.

Your previous LeRobot v3 conversion must be checked against the LeRobot revision in OpenPI's lock. Merely naming a folder/repository is not a schema conversion. Both front/down cameras need distinct image keys and masks, consistent extrinsics and training/inference order. No camera adapter or new token-concatenation implementation is added by this prerequisite kit.

Replace `YOUR_REGISTERED_PI05_CONFIG` below with that real config name. First compute training-set normalization (do not use held-out evaluation episodes):

```bash
cd /opt/openpi
/opt/openpi/.venv/bin/python scripts/compute_norm_stats.py --config-name YOUR_REGISTERED_PI05_CONFIG
```

Full fine-tuning:

```bash
/opt/openpi/.venv/bin/python /opt/training/train_pi05.py \
  --config YOUR_REGISTERED_PI05_CONFIG --mode full \
  --exp-name uavflow-full-v1 --batch-size 8 --steps 30000
```

LoRA fine-tuning, optionally initialized from the first-stage **JAX params directory**:

```bash
/opt/openpi/.venv/bin/python /opt/training/train_pi05.py \
  --config YOUR_REGISTERED_PI05_CONFIG --mode lora \
  --exp-name clover-lora-v1 --batch-size 4 --steps 10000 \
  --initial-params /workspace/checkpoints/STAGE1_CONFIG/uavflow-full-v1/STEP/params
```

The second-stage config must describe the Clover dataset and its statistics. Action shapes/model architecture must remain compatible with the initial checkpoint; the launcher does not convert weights or merge adapters. Without `--initial-params`, the config's own weight loader is used. In LoRA mode it selects both upstream LoRA model variants, obtains the matching freeze filter and disables EMA. Full mode restores the standard variants and trains all parameters. Both keep the original config name/assets directory, save under `/workspace/checkpoints/<config>/<experiment>`, disable WandB upload and refuse overwrites. Choose unique experiment names; `--resume` resumes that run instead of starting a new adaptation. No training or downloads of model weights happen at image startup.

## Linux runtime with Compose

After building/pulling images, set IMAGE_REPO and IMAGE_TAG to the published names. Run one service:

```bash
docker compose -f compose.training.yml up -d train
docker compose -f compose.training.yml exec --user trainer train \
  /opt/openpi/.venv/bin/python /opt/training/check_gpu.py
```

`train` and `tgrpo` each request all available GPUs; do not start both together on the same host without explicitly assigning disjoint devices. They have separate persistent volumes. These Compose files do not connect a complete RL rollout loop to Clover.

For the original simulator build, camera/Unreal upload, startup and diagnosis, see SIMULATOR.md. Its original `clover-sim:v1` tag examples remain usable for standalone sim builds; when using this release's PowerShell publisher set `CLOVER_IMAGE=YOUR_USER/clover-suite:v2-sim` in `.env` for the simulator runtime.

## Validation and remaining checks

Static shell/Python syntax, YAML/XML parsing, upstream API-field compatibility and the inherited coordinate tests were checked. Docker and PowerShell executables are unavailable in the authoring environment: no image build, PowerShell execution, dependency installation, training or GPU/Unreal run was performed. Image builds include dependency consistency checks and will fail rather than hide conflicts. Upstream old ROS repositories or third-party requirement pins may need repairs. Verify a small GPU batch before a long paid run.

Sources checked 30 November 2026:
- https://docs.docker.com/desktop/setup/install/windows-install/
- https://docs.docker.com/compose/how-tos/gpu-support/
- https://github.com/Physical-Intelligence/openpi/tree/215abfb217dbac7d5f1273282331b9b1866c0479
- https://github.com/buaa-colalab/UAV-Flow/tree/db77227379f07ff50eb111130b89063945459804
- https://arxiv.org/html/2611.17163v1
- https://docs.runpod.io/pods/templates/manage-templates
