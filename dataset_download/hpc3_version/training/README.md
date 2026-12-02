# HPC3 UAV-Flow π0.5 full fine-tuning and publication

Extract this kit on HPC3 and submit all jobs from its directory. The default shared base is /pub/$USER/uavflow. Export BASE before submission to change it. The training job uses the previously built Clover v2-train Linux amd64 image and the converter's completed local/uavflow LeRobot v2.1 directory. The CPU download job uses the separate converter Conda environment.

## Resume downloading with eight workers

Run `sbatch download.sbatch` from the kit. Set BASE to the same base directory used previously. The downloader reuses the original pinned revision, raw directory and download metadata. All 54 shards are eligible so incomplete lower-numbered shards get another attempt. Check progress with `squeue -u "$USER"` and the slurm-JOBID.out log. After the download succeeds, run convert.sbatch from the original converter kit. Expect lerobot/local/uavflow/meta/openpi/norm_stats.json and conversion.json before training.

## Prepare the runtime once

Submit the dedicated CPU pull job from this kit's directory. Its Slurm request is 24 CPUs, 64 GB RAM and 8 hours on the standard partition; replace the account with your permitted CPU lab account. The job uses Slurm's node-local `$TMPDIR` for both the Singularity download cache and the temporary build files, and writes the completed SIF to /pub. Ensure `$TMPDIR` has room for the image's downloaded layers and expanded filesystem; its contents are removed when the job ends, so retries download layers again. The job checks available filesystem space and verifies the resulting SIF. A private Docker Hub image requires authenticated access before this pull.

```bash
export CPU_ACCOUNT=your_cpu_account
sbatch -A "$CPU_ACCOUNT" pull.sbatch
```

The expected OpenPI revision is 215abfb217dbac7d5f1273282331b9b1866c0479. Set TRAIN_SIF if you already have the matching image elsewhere. Use SINGULARITY_MODULE to select a versioned module if needed. The SIF verification bypasses the image's RunPod entrypoint. No Docker daemon or root access is needed on HPC3. If conversion fails at `Creating SIF file...` with `signal: killed`, check `sacct -j JOBID --format=JobID,State,ExitCode,ReqMem,MaxRSS,Elapsed` and the available space in `$TMPDIR` reported in the pull job log. If Slurm reports OUT_OF_MEMORY, increase the pull job's `--mem` and CPU allocation together. The `setxattr user.rootlesscontainers` warnings during unpacking are generally harmless. A partial destination file may need to be moved before retrying.

Log into the Hub once on HPC3 with a write token authorized for the destination. Use the default private token location in your HPC3 home. Example using the converter environment:

```bash
env -u HF_HOME -u HF_TOKEN_PATH XDG_CACHE_HOME="$HOME/.cache" \
  "/pub/$USER/envs/uavflow-convert/bin/huggingface-cli" login
```

## Submit training and automatic publication

Set the two Slurm accounts to your authorized accounts for the gpu32 and standard partitions. The RTX6000 Blackwell queue requires a gpu32 lab account. Use a dedicated new Hub model repository. Run these in the extracted training kit directory after conversion succeeds.

```bash
export GPU_ACCOUNT=your_gpu_account
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_hf_username/pi05-uavflow
job=$(sbatch --parsable -A "$GPU_ACCOUNT" train.sbatch) &&
  sbatch -A "$CPU_ACCOUNT" --dependency="afterok:${job%%;*}" \
    publish.sbatch uavflow-full "$MODEL_REPO"
```

The uploader creates a private model repository by default. Append --public to the publish.sbatch arguments if you want a publicly visible model. The CPU job publishes the final inference parameters, normalization assets, adapter, config and model card after a successful training exit. Optimizer state stays on HPC3. An upload failure can be retried with the same publish.sbatch command without its dependency.

Default training requests two RTX6000 Blackwell GPUs (96 GB each) on one node, global batch size 4 (two samples per GPU), 30,000 optimizer updates, all parameters trainable, and a checkpoint every 250 updates plus a final checkpoint. OpenPI uses JAX fully sharded data parallel training over all visible GPUs; one Slurm task launches one Python process, not one process per GPU. These are starting settings, not a measured convergence or memory guarantee. Monitor loss and GPU memory in a short trial. A batch of 4 over 30,000 updates samples 120,000 frame windows, less than one pass over the full dataset. Set --steps to approximately ceil(total_frames / batch_size) per desired epoch. Use a separate experiment name when changing the optimization budget.

To use four RTX6000 GPUs on the same node, override the request at submission. `--batch` is the global batch, so it must be divisible by the number of GPUs. Keep the batch and experiment name consistent when resuming a run.

```bash
sbatch -A "$GPU_ACCOUNT" --gres=gpu:RTX6000:4 \
  train.sbatch --experiment uavflow-4gpu --batch 8 --steps 30000
```

For automatic publication after a four-GPU job, use the same dependent-job pattern above and pass `uavflow-4gpu` as the first argument to publish.sbatch. For two GPUs, submit train.sbatch as shown above. The trainer prints JAX's GPU list and samples per GPU, and fails if JAX sees fewer GPUs than Slurm allocated. Verify that the v2-train image's pinned CUDA/JAX stack can run on the RTX6000 Blackwell nodes with a short pilot before the full run. If it cannot, rebuild the training image with a compatible JAX/CUDA stack; changing the Slurm GPU request alone cannot fix a CUDA compatibility error.

For a two-update check using the converter pilot, submit:

```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch --repo local/uavflow-pilot \
  --experiment pilot-2gpu --steps 2 --batch 4 --save-every 1
```

For an interrupted run, resubmit the same training command and schedule a fresh dependent publication using the new job ID. Slurm's afterok dependency on a failed or timed-out job does not transfer. Completed checkpoints live under $BASE/training/checkpoints/pi05_uavflow/EXPERIMENT/. The trainer restores optimizer state and model weights from the last saved step. Data shuffling may replay windows on restart. The initial run needs network access for base weights and tokenizer. Checkpoints and caches need to remain available across allocations. Resuming on a different number of GPUs requires checkpoint resharding; keep the GPU count fixed for an experiment unless you have verified this with a short resume trial.

[HPC3 hardware](https://rcic.uci.edu/hpc3/specs.html) · [RCIC Slurm examples](https://rcic.uci.edu/slurm/examples.html) · [OpenPI](https://github.com/Physical-Intelligence/openpi)
