# Quick Reference: HF Token & Training Metrics Setup

## TL;DR - Quick Start

### 1. Set Up HuggingFace Token (1-minute setup)

```bash
# On HPC3
mkdir -p ~/.cache/huggingface

# Option A: Using converter environment
env -u HF_HOME -u HF_TOKEN_PATH XDG_CACHE_HOME="$HOME/.cache" \
  "/pub/$USER/envs/uavflow-convert/bin/huggingface-cli" login

# Option B: Using system huggingface-cli
huggingface-cli login

# When prompted, paste your HF token from https://huggingface.co/settings/tokens
# Then verify it worked:
cat ~/.cache/huggingface/token
```

### 2. Enable Training Metrics Logging

```bash
# Use the new train_with_logging.py instead of train.py
sbatch -A your_gpu_account train.sbatch train_with_logging.py \
  --repo local/uavflow \
  --experiment my-experiment

# Check metrics file
cat /work/training/runs/my-experiment/training_metrics.json
```

---

## What These Variables Do

### HF_TOKEN_PATH
- **What**: Path to your HuggingFace authentication token
- **Default location**: `~/.cache/huggingface/token`
- **Purpose**: Authenticates you to download models and upload datasets
- **In container**: `$HOME/.cache/huggingface/token` (passed from host)

### HF_HOME
- **What**: HuggingFace cache directory
- **Default location**: `~/.cache/huggingface`
- **Purpose**: Stores downloaded models, datasets, and metadata
- **In container**: `/work/cache/huggingface`

---

## Get Your HF Token

1. Go to: https://huggingface.co/settings/tokens
2. Click "New token"
3. Set:
   - Name: "HPC3 Training"
   - Type: "read" (minimum) or "write" (to upload models)
4. Click "Generate"
5. Copy the token (looks like: `hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`)

---

## Set Up Token on HPC3

```bash
# Step 1: Create cache directory
mkdir -p ~/.cache/huggingface

# Step 2: Log in with your token
huggingface-cli login
# When prompted, paste your token

# Step 3: Verify
cat ~/.cache/huggingface/token
# Should show your HF token starting with "hf_"

# Step 4: Set permissions (important!)
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

---

## How Training Scripts Use These

### In job.sh (Singularity setup):
```bash
export SINGULARITYENV_HF_TOKEN_PATH="$HOME/.cache/huggingface/token"
export SINGULARITYENV_HF_HOME=/work/cache/huggingface
```

### In train.py:
```python
# Uses HF_TOKEN_PATH to authenticate
# Uses HF_HOME to cache downloaded models
# These are set by job.sh before running Python
```

---

## Enable Metrics Logging

### Option 1: Use train_with_logging.py (Recommended)
```bash
sbatch -A your_gpu_account train.sbatch train_with_logging.py --repo local/uavflow
```

This saves:
- `training_metrics.json` - Per-step metrics
- `run_config.json` - Configuration used
- `summary.json` - Final summary

### Option 2: Enable W&B
```bash
# 1. Create account at https://wandb.ai/
# 2. Get API key from https://wandb.ai/settings/account/api-keys
# 3. Run login
wandb login
# 4. Submit training with --enable-wandb flag
sbatch -A your_gpu_account train.sbatch train_with_logging.py --enable-wandb
```

### Option 3: Modify Original train.py
Edit line 60 in `train.py`:
```python
# Change this:
wandb_enabled=False

# To this:
wandb_enabled=True
```

---

## Check Your Training Metrics

```bash
# View metrics file
cat /work/training/runs/my-experiment/training_metrics.json | jq '.'

# Count total entries logged
cat /work/training/runs/my-experiment/training_metrics.json | jq 'length'

# View latest entry
cat /work/training/runs/my-experiment/training_metrics.json | jq '.[-1]'

# View all loss values (if logged)
cat /work/training/runs/my-experiment/training_metrics.json | jq '.[].loss'

# View training configuration
cat /work/training/runs/my-experiment/run_config.json | jq '.'

# View training summary
cat /work/training/runs/my-experiment/summary.json | jq '.'
```

---

## Full Training Command Example

```bash
# 1. Set your accounts and model repo
export GPU_ACCOUNT=gpu_account_name
export CPU_ACCOUNT=cpu_account_name
export MODEL_REPO=your_username/pi05-uavflow

# 2. Submit training with metrics
job=$(sbatch --parsable -A "$GPU_ACCOUNT" \
  train.sbatch train_with_logging.py \
  --repo local/uavflow \
  --experiment full-training \
  --steps 30000 \
  --batch 4 \
  --save-every 250)

# 3. Monitor training
echo "Job ID: $job"
squeue -u "$USER"

# 4. Check metrics in real-time
watch 'tail -20 /work/training/runs/full-training/training_metrics.json | jq "."'

# 5. After training completes, publish to HF (optional)
sbatch -A "$CPU_ACCOUNT" --dependency="afterok:${job%%;*}" \
  publish.sbatch uavflow-full "$MODEL_REPO"
```

---

## Troubleshooting

### "Token not found" error
```bash
# Check if token file exists
ls -la ~/.cache/huggingface/token

# If not found, login again
huggingface-cli login
```

### "Permission denied" on token file
```bash
# Fix permissions
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

### "No metrics being logged"
```bash
# Verify you're using train_with_logging.py, not train.py
# Check the metrics file exists
ls -la /work/training/runs/my-experiment/

# View metrics
cat /work/training/runs/my-experiment/training_metrics.json
```

### Training fails with "GPU not found"
```bash
# Check GPU allocation
sinfo -p gpu

# Check job status
squeue -u "$USER"

# View detailed error
tail -100 slurm-*.out
```

---

## Files Reference

| File | Purpose | Location |
|------|---------|----------|
| `train.py` | Original training script (no logging) | `hpc3_version/training/` |
| `train_with_logging.py` | Enhanced with metrics logging | `hpc3_version/training/` |
| `train.sbatch` | Slurm batch script | `hpc3_version/training/` |
| `job.sh` | Singularity setup script (sets HF vars) | `hpc3_version/training/` |
| `HF token` | Your authentication token | `~/.cache/huggingface/token` |

---

## Common Metrics Output

After training, `training_metrics.json` contains:

```json
[
  {
    "step": 0,
    "type": "config",
    "config": {
      "experiment": "my-experiment",
      "total_steps": 30000,
      "batch_size": 4,
      ...
    }
  },
  {
    "step": 1000,
    "timestamp": "2024-12-02T10:30:45.123456",
    "elapsed_seconds": 3600,
    "loss": 0.0234,  // If logged
    "learning_rate": 0.0001  // If logged
  },
  ...
  {
    "step": 30000,
    "type": "completion",
    "status": "success",
    "final_checkpoint": "/work/training/checkpoints/pi05_uavflow/my-experiment/29999"
  }
]
```

---

## Environment Variables Summary

| Variable | Value | Where Set | Used By |
|----------|-------|-----------|---------|
| `HF_TOKEN_PATH` | `$HOME/.cache/huggingface/token` | job.sh | Singularity container |
| `HF_HOME` | `/work/cache/huggingface` | job.sh | OpenPI training |
| `HF_LEROBOT_HOME` | `/work/lerobot` | job.sh | train.py |
| `BASE` | `/pub/$USER/uavflow` | Your shell | Slurm script |
| `GPU_ACCOUNT` | Your GPU account | Your shell | sbatch command |
| `CPU_ACCOUNT` | Your CPU account | Your shell | sbatch command |

---

## Next Steps

1. ✅ Create HF token at https://huggingface.co/settings/tokens
2. ✅ Run `huggingface-cli login` on HPC3
3. ✅ Use `train_with_logging.py` for training with metrics
4. ✅ Monitor metrics: `cat /work/training/runs/*/training_metrics.json`
5. ✅ (Optional) Set up W&B for real-time dashboards
