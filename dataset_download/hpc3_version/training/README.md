# HPC3 UAV-Flow π0.5 full fine-tuning and publication

Extract this kit on HPC3 and submit all jobs from its directory. The default shared base is /pub/$USER/uavflow. Export BASE before submission to change it. The training job uses the previously built Clover v2-train Linux amd64 image and the converter's completed local/uavflow LeRobot v2.1 directory. The CPU download job uses the separate converter Conda environment.

## Resume downloading with eight workers

Run `sbatch download.sbatch` from the kit. Set BASE to the same base directory used previously. The downloader reuses the original pinned revision, raw directory and download metadata. All 54 shards are eligible so incomplete lower-numbered shards get another attempt. Check progress with `squeue -u "$USER"` and the slurm-JOBID.out log. After the download succeeds, run convert.sbatch from the original converter kit. Expect lerobot/local/uavflow/meta/openpi/norm_stats.json and conversion.json before training.

## Prepare the runtime once

On an interactive CPU allocation, load Singularity and pull your published training image. Allow space for the pull cache, temporary unpacking, SIF, base model, HF Arrow cache and multiple large local training checkpoints. For shared lab storage choose directories writable by your user. A private Docker Hub image requires adding --docker-login to singularity pull.

```bash
export BASE="/pub/$USER/uavflow"
module load singularity
mkdir -p "$BASE"/{singularity-cache,singularity-tmp}
export SINGULARITY_CACHEDIR="$BASE/singularity-cache"
export SINGULARITY_TMPDIR="$BASE/singularity-tmp"
singularity pull "$BASE/v2-train.sif" docker://anhadhv/clover-suite:v2-train
singularity exec "$BASE/v2-train.sif" /opt/openpi/.venv/bin/python -c 'import jax, openpi; print(jax.__version__)'
```

The expected OpenPI revision is 215abfb217dbac7d5f1273282331b9b1866c0479. Set TRAIN_SIF if you already have the matching image elsewhere. Use SINGULARITY_MODULE to select a versioned module if needed. A failed pull usually means the tag was never published successfully, the registry is unreachable, or the unpack area is full. The Singularity exec command bypasses the image's RunPod entrypoint. No Docker daemon or root access is needed on HPC3.

Log into the Hub once on HPC3 with a write token authorized for the destination. Use the default private token location in your HPC3 home. Example using the converter environment:

```bash
env -u HF_HOME -u HF_TOKEN_PATH XDG_CACHE_HOME="$HOME/.cache" \
  "/pub/$USER/envs/uavflow-convert/bin/huggingface-cli" login
```

## Submit training and automatic publication

Set the two Slurm accounts to your authorized accounts for the gpu and standard partitions. Use a dedicated new Hub model repository. Run these in the extracted training kit directory after conversion succeeds.

```bash
export GPU_ACCOUNT=your_gpu_account
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_hf_username/pi05-uavflow
job=$(sbatch --parsable -A "$GPU_ACCOUNT" train.sbatch) &&
  sbatch -A "$CPU_ACCOUNT" --dependency="afterok:${job%%;*}" \
    publish.sbatch uavflow-full "$MODEL_REPO"
```

The uploader creates a private model repository by default. Append --public to the publish.sbatch arguments if you want a publicly visible model. The CPU job publishes the final inference parameters, normalization assets, adapter, config and model card after a successful training exit. Optimizer state stays on HPC3. An upload failure can be retried with the same publish.sbatch command without its dependency.

Default training uses one 80 GB A100, batch size 4, 30,000 optimizer updates, all parameters trainable, and a checkpoint every 250 updates plus a final checkpoint. These are starting settings, not a measured convergence or memory guarantee. Monitor loss and GPU memory in a short trial. A batch of 4 over 30,000 updates samples 120,000 frame windows, less than one pass over the full dataset. Set --steps to approximately ceil(total_frames / batch_size) per desired epoch. Use a separate experiment name when changing the optimization budget.

For a two-update check using the converter pilot, submit:

```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch --repo local/uavflow-pilot \
  --experiment pilot --steps 2 --batch 2 --save-every 1
```

For an interrupted run, resubmit the same training command and schedule a fresh dependent publication using the new job ID. Slurm's afterok dependency on a failed or timed-out job does not transfer. Completed checkpoints live under $BASE/training/checkpoints/pi05_uavflow/EXPERIMENT/. The trainer restores optimizer state and model weights from the last saved step. Data shuffling may replay windows on restart. The initial run needs network access for base weights and tokenizer. Checkpoints and caches need to remain available across allocations. For more GPU memory, request two A100s on the same node with --gres=gpu:A100:2 before the script name and choose a batch divisible by two. The script shards the model across visible GPUs.

[HPC3 hardware](https://rcic.uci.edu/hpc3/specs.html) · [RCIC Slurm examples](https://rcic.uci.edu/slurm/examples.html) · [OpenPI](https://github.com/Physical-Intelligence/openpi)
