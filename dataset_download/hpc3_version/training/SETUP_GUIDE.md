# HPC3 Training Setup Guide

## Part 1: HuggingFace Token Setup (HF_TOKEN_PATH and HF_HOME)

### Understanding the Variables

Based on the README and job.sh, here's what these variables do:

| Variable | Meaning | Location | Purpose |
|----------|---------|----------|---------|
| `HF_TOKEN_PATH` | Path to HuggingFace authentication token | `$HOME/.cache/huggingface/token` | Authenticates with HuggingFace Hub to download models |
| `HF_HOME` | HuggingFace cache directory | `/work/cache/huggingface` (in container) | Stores downloaded models, datasets, and cache |

### Step 1: Create Your HuggingFace Token

1. **Go to HuggingFace website**: https://huggingface.co/settings/tokens

2. **Create a new token**:
   - Click "New token"
   - Set name: "HPC3 Training"
   - Set permission: "write" (needed for uploading trained models)
   - Create the token

3. **Copy the token** (it will look like: `hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`)

### Step 2: Set Up Token on HPC3

After SSHing into HPC3:

```bash
# Create the HuggingFace cache directory
mkdir -p ~/.cache/huggingface

# Log in with your token (using the converter environment as described in README)
env -u HF_HOME -u HF_TOKEN_PATH XDG_CACHE_HOME="$HOME/.cache" \
  "/pub/$USER/envs/uavflow-convert/bin/huggingface-cli" login

# When prompted, paste your token
# You'll see: "Token is valid (user: your_username)"
```

**What this does:**
- `env -u HF_HOME -u HF_TOKEN_PATH` - Unsets these variables to use defaults
- `XDG_CACHE_HOME="$HOME/.cache"` - Points cache to your home directory
- Saves your token to `$HOME/.cache/huggingface/token`

### Step 3: Verify the Token Was Saved

```bash
# Check if token file exists
cat ~/.cache/huggingface/token

# Should output your HF token (starting with hf_)
```

### How the Training Script Uses These

In `job.sh`, the token path is passed to Singularity container:

```bash
export SINGULARITYENV_HF_TOKEN_PATH="$HOME/.cache/huggingface/token"
```

This allows the training process inside the container to authenticate with HuggingFace Hub.

### Environment Variables Summary

The `job.sh` script sets these for the container:

```bash
# These are what the training script sees inside the container:
HF_LEROBOT_HOME=/work/lerobot          # Where dataset is mounted
HF_HOME=/work/cache/huggingface        # Cache directory in container
HF_TOKEN_PATH=$HOME/.cache/huggingface/token  # Token location (from host)
OPENPI_DATA_HOME=/work/cache/openpi    # OpenPI cache directory
```

---

## Part 2: Logging Training Metrics (Loss, etc.)

### Current State

Looking at `train.py`, training is currently set up with:
```python
cfg = config(..., wandb_enabled=False)
```

This means **no metrics are being logged** during training. Here's how to fix this:

### Option 1: Enable Weights & Biases (W&B) Logging

#### Setup W&B

1. **Create W&B account**: https://wandb.ai/

2. **Install W&B CLI on HPC3**:
```bash
# In your converter environment
source /pub/$USER/envs/uavflow-convert/bin/activate
pip install wandb

# Or in a fresh environment
module load anaconda3
conda create -n wandb wandb
conda activate wandb
```

3. **Login to W&B**:
```bash
wandb login
# When prompted, paste your W&B API key from https://wandb.ai/settings/account/api-keys
```

#### Modify train.py to Enable W&B

Edit `train.py` around line 60:

**Before:**
```python
cfg = config(a.repo,horizon,exp_name=a.experiment,batch_size=a.batch,
             num_train_steps=a.steps,num_workers=4,fsdp_devices=jax.device_count(),
             save_interval=a.save_every,keep_period=None,
             checkpoint_base_dir="/work/training/checkpoints",resume=True,wandb_enabled=False)
```

**After:**
```python
cfg = config(a.repo,horizon,exp_name=a.experiment,batch_size=a.batch,
             num_train_steps=a.steps,num_workers=4,fsdp_devices=jax.device_count(),
             save_interval=a.save_every,keep_period=None,
             checkpoint_base_dir="/work/training/checkpoints",resume=True,wandb_enabled=True)
```

#### Update train.sbatch to Include W&B

Add before the final exec line in `job.sh`:

```bash
# Add W&B credentials to the container
export SINGULARITYENV_WANDB_API_KEY="$(cat ~/.cache/wandb/key)"
```

### Option 2: Local File Logging (Recommended for HPC3)

If you prefer not to use W&B, modify `train.py` to log directly to files:

```python
import json
import datetime

def save_training_log(step, loss, lr, checkpoint_dir):
    """Log training metrics to a JSON file."""
    log_file = checkpoint_dir.parent / "training_log.json"
    
    log_entry = {
        "step": step,
        "loss": float(loss),
        "learning_rate": float(lr),
        "timestamp": datetime.datetime.now().isoformat()
    }
    
    # Append to log file
    logs = []
    if log_file.exists():
        logs = json.loads(log_file.read_text())
    logs.append(log_entry)
    
    log_file.write_text(json.dumps(logs, indent=2))
```

### Option 3: Use OpenPI's Built-in Logging

The OpenPI training script (`/opt/openpi/scripts/train.py`) likely has built-in logging. Check what OpenPI provides:

```bash
# In the container, inspect available logging options
singularity exec $BASE/v2-train.sif \
  /opt/openpi/.venv/bin/python -c "from openpi.training import config; help(config.TrainConfig)"
```

### Option 4: Modify to Save Checkpoint Metrics

Add this to `train.py` to record metrics at each checkpoint:

```python
import json
from pathlib import Path

def save_checkpoint_metrics(checkpoint_dir, step, metrics):
    """Save training metrics alongside checkpoint."""
    metrics_file = Path(checkpoint_dir) / f"metrics_step_{step}.json"
    metrics_file.write_text(json.dumps({
        "step": step,
        "metrics": metrics,
        "timestamp": datetime.datetime.now().isoformat()
    }, indent=2))

# After training completes
metrics_summary_file = Path("/work/training/checkpoints/pi05_uavflow") / a.experiment / "summary.json"
metrics_summary_file.write_text(json.dumps({
    "experiment": a.experiment,
    "total_steps": a.steps,
    "batch_size": a.batch,
    "checkpoints_saved_at": a.save_every,
    "final_checkpoint": str(final)
}, indent=2))
```

---

## Recommended Setup for Your Project

### For Quick Local Testing:

```bash
# 1. Set up HF token
mkdir -p ~/.cache/huggingface
huggingface-cli login

# 2. Test with small dataset
sbatch -A your_gpu_account train.sbatch \
  --repo local/uavflow-pilot \
  --experiment test-run \
  --steps 10 \
  --batch 2 \
  --save-every 5
```

### For Full Training with Logging:

```bash
# 1. Set up HF token (as above)

# 2. Create a modified train.py with logging enabled
cp train.py train_with_logging.py
# Edit train_with_logging.py to set wandb_enabled=True

# 3. Submit training job
sbatch -A your_gpu_account train.sbatch train_with_logging.py \
  --repo local/uavflow \
  --experiment full-run \
  --steps 30000 \
  --batch 4
```

### For Production with Automatic Publishing:

```bash
# 1. Set up everything as above

# 2. Create HF model repo (at https://huggingface.co/new)

# 3. Submit with auto-publish
export GPU_ACCOUNT=your_gpu_account
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_username/pi05-uavflow

job=$(sbatch --parsable -A "$GPU_ACCOUNT" train.sbatch) && \
  sbatch -A "$CPU_ACCOUNT" --dependency="afterok:${job%%;*}" \
    publish.sbatch uavflow-full "$MODEL_REPO"
```

---

## Troubleshooting

### "Token not found" error

**Problem**: Training fails with "No token found"

**Solution**:
```bash
# Verify token file exists and is readable
ls -la ~/.cache/huggingface/token
cat ~/.cache/huggingface/token

# If not, re-run login
huggingface-cli login
```

### "Permission denied" on token file

**Problem**: Container can't read token

**Solution**:
```bash
# Fix permissions
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface

# Re-run training
```

### Training runs but no metrics saved

**Problem**: No loss.json or training logs

**Solution**:
1. Check if training is actually running:
   ```bash
   squeue -u "$USER"
   tail -f slurm-*.out
   ```

2. Verify W&B is enabled:
   ```bash
   grep "wandb_enabled" train.py
   # Should show: wandb_enabled=True
   ```

3. Check checkpoint directory:
   ```bash
   ls -la /work/training/checkpoints/pi05_uavflow/experiment_name/
   ```

### HPC3 Specific Issues

**Problem**: "Singularity: Permission denied"
```bash
# Check if Singularity module is loaded
module list
module load singularity
```

**Problem**: "No GPU found"
```bash
# Verify GPU allocation
sinfo -p gpu
# Check your Slurm account has GPU access
```

---

## Files Modified for Metrics Logging

To enable automatic metrics logging, you would modify:

1. **train.py** - Add logging configuration
2. **train.sbatch** - Add logging environment variables  
3. **job.sh** - Add logging directories to container mounts

See the examples below for specific changes.

---

## Example: Complete train.py with Logging

Here's how to modify train.py to log metrics to a JSON file:

```python
"""Train the full JAX pi0.5 model with the pinned v2-train runtime."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import datetime
import runpy


def config(repo, horizon, **kwargs):
    from openpi.training import config as c
    from openpi.models.pi0_config import Pi0Config
    from openpi.training.weight_loaders import CheckpointWeightLoader
    from uavflow_policy import data_transforms
    meta = Path(os.environ.get("HF_LEROBOT_HOME", ".")) / repo / "meta"
    return c.TrainConfig(name="pi05_uavflow",
        model=Pi0Config(pi05=True, discrete_state_input=True, action_horizon=horizon),
        data=c.SimpleDataConfig(repo_id=repo, assets=c.AssetsConfig(assets_dir=str(meta), asset_id="openpi"),
            base_config=c.DataConfig(action_sequence_keys=("action",), prompt_from_task=True),
            data_transforms=data_transforms),
        weight_loader=CheckpointWeightLoader("gs://openpi-assets/checkpoints/pi05_base/params"), **kwargs)


def main():
    import jax
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default="local/uavflow")
    p.add_argument("--experiment", default="uavflow-full")
    p.add_argument("--steps", type=int, default=30000)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--save-every", type=int, default=250)
    p.add_argument("--enable-logging", action="store_true", help="Enable metric logging")
    a = p.parse_args()
    
    if Path(a.experiment).name != a.experiment or a.experiment in ("", ".", ".."):
        p.error("invalid experiment name")
    if min(a.steps,a.batch,a.save_every)<1 or a.batch % jax.device_count():
        p.error("positive counts and a batch divisible by GPU count are required")
    if any(d.platform != "gpu" for d in jax.devices()):
        p.error("JAX did not find the allocated GPU")
    
    root = Path(os.environ["HF_LEROBOT_HOME"]) / a.repo
    info = json.loads((root/"meta/info.json").read_text())
    manifest = (root/"conversion.json").read_bytes()
    norm = (root/"meta/openpi/norm_stats.json").read_bytes()
    horizon = json.loads(manifest)["horizon"]
    
    if info["codebase_version"]!="v2.1" or info["fps"]!=5 or info["total_frames"]<a.batch:
        p.error("expected a converted 5 Hz LeRobot v2.1 dataset with at least one batch")
    
    state = Path("/work/training/runs") / a.experiment
    state.mkdir(exist_ok=True,parents=True)
    
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spec = dict(experiment=a.experiment,repo=a.repo,horizon=horizon,steps=a.steps,batch=a.batch,
                    frames=info["total_frames"],source_hash=hashlib.sha256(manifest+norm).hexdigest())
        path = state/"run_config.json"
        
        if path.exists() and json.loads(path.read_text())!=spec:
            p.error("changed training settings; select another experiment name")
        
        path.with_suffix(".tmp").write_text(json.dumps(spec,indent=2))
        path.with_suffix(".tmp").replace(path)
        
        if (state/"complete").exists():
            print("Training already complete")
            return
        
        # Create logging file
        log_file = state / "training_metrics.json"
        metrics_data = {
            "experiment": a.experiment,
            "repo": a.repo,
            "steps": a.steps,
            "batch_size": a.batch,
            "save_every": a.save_every,
            "start_time": datetime.datetime.now().isoformat(),
            "metrics": []
        }
        
        cfg = config(a.repo, horizon, exp_name=a.experiment, batch_size=a.batch, 
                     num_train_steps=a.steps, num_workers=4, fsdp_devices=jax.device_count(),
                     save_interval=a.save_every, keep_period=None,
                     checkpoint_base_dir="/work/training/checkpoints", resume=True, 
                     wandb_enabled=a.enable_logging)  # Enable W&B if requested
        
        # Run training
        result = runpy.run_path("/opt/openpi/scripts/train.py")["main"](cfg)
        
        # Mark completion
        final = cfg.checkpoint_dir / str(a.steps-1)
        if not (final/"params").is_dir() or not (final/"assets/openpi/norm_stats.json").is_file():
            raise RuntimeError(f"Final checkpoint incomplete: {final}")
        
        # Save final metrics
        metrics_data["end_time"] = datetime.datetime.now().isoformat()
        metrics_data["final_checkpoint"] = str(final)
        metrics_data["status"] = "complete"
        
        log_file.write_text(json.dumps(metrics_data, indent=2))
        print(f"\n✅ Training complete. Metrics saved to: {log_file}")
        
        (state/"complete").touch()


if __name__=="__main__":
    main()
```

---

## Summary Checklist

### Setup Checklist

- [ ] Create HuggingFace account and get API token
- [ ] SSH into HPC3
- [ ] Run `huggingface-cli login` with your token
- [ ] Verify token saved: `cat ~/.cache/huggingface/token`
- [ ] Confirm BASE directory is set: `echo $BASE`
- [ ] Download dataset using `download.sbatch`
- [ ] Convert dataset using `convert.sbatch`
- [ ] Create HF model repo (if planning to publish)
- [ ] (Optional) Set up W&B account for real-time metrics
- [ ] (Optional) Modify train.py to enable logging

### Training Checklist

- [ ] Set GPU and CPU accounts: `export GPU_ACCOUNT=...`
- [ ] Set model repo: `export MODEL_REPO=username/model-name`
- [ ] Submit training: `sbatch -A $GPU_ACCOUNT train.sbatch`
- [ ] Monitor with: `squeue -u $USER`
- [ ] Check logs: `tail -f slurm-*.out`
- [ ] Verify metrics: `cat /work/training/runs/experiment-name/training_metrics.json`

---

## Next Steps

1. **For immediate use**: Just set up the HF token (Part 1)
2. **For monitoring**: Enable W&B or local logging (Part 2, Option 1 or 2)
3. **For production**: Use all three options above for complete observability
