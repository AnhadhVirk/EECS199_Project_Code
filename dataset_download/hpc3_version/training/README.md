# HPC3 Training with Automatic Metrics Logging

**📖 START HERE:** See [../../COMPREHENSIVE_README.md](../../COMPREHENSIVE_README.md) for the complete training guide.

## Quick Start

```bash
export GPU_ACCOUNT=your_gpu_account

# 1. Setup HuggingFace token (one-time)
mkdir -p ~/.cache/huggingface
huggingface-cli login  # Paste token from https://huggingface.co/settings/tokens

# 2. Submit training (automatically logs metrics)
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment my-training \
  --steps 30000 \
  --batch 4

# 3. Monitor metrics in real-time
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

## Overview

Training automatically records all metrics to JSON files for analysis and visualization.

**Key Features:**
✅ Automatic JSON metric logging (no configuration needed)
✅ Training uses `train_with_logging.py` by default
✅ Metrics saved per step to `/work/training/runs/{experiment}/`
✅ Graceful handling of interruptions
✅ Configuration snapshot and final summary

## Files

| File | Purpose |
|------|---------|
| `train.sbatch` | Slurm job script (uses train_with_logging.py) |
| `train.py` | Original training script |
| `train_with_logging.py` | Enhanced with automatic metrics logging |
| `job.sh` | Singularity container setup |
| `publish.sbatch` | Model publishing to HuggingFace Hub |
| `QUICK_REFERENCE_TOKENS.md` | Quick reference for setup |
| `SETUP_GUIDE.md` | Detailed setup guide |

## Training Workflow

### 1. Setup (One-time)

```bash
# Create HF token cache directory
mkdir -p ~/.cache/huggingface

# Get token from https://huggingface.co/settings/tokens
# Create new token with "read" or "write" permission

# Login on HPC3
huggingface-cli login
# When prompted, paste your HF token

# Verify
cat ~/.cache/huggingface/token
# Should show token starting with "hf_"

# Set permissions
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

### 2. Submit Training Job

```bash
export GPU_ACCOUNT=your_gpu_account
export BASE="/pub/$USER/uavflow"

# Standard training (1 epoch on converted full dataset)
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment full-training \
  --steps 30000 \
  --batch 4 \
  --save-every 250
```

**train.sbatch automatically uses train_with_logging.py** - all metrics are logged to JSON files automatically.

### 3. Monitor Training

```bash
# Real-time metrics
watch 'tail -20 /work/training/runs/full-training/training_metrics.json | jq "."'

# View complete metrics
cat /work/training/runs/full-training/training_metrics.json | jq '.'

# View training configuration
cat /work/training/runs/full-training/run_config.json | jq '.'

# View final summary
cat /work/training/runs/full-training/summary.json | jq '.'
```

### 4. Publish Model (Optional)

After training completes:

```bash
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_hf_username/pi05-uavflow

sbatch -A "$CPU_ACCOUNT" publish.sbatch uavflow-full "$MODEL_REPO"
```

## Metrics Output

### Directory Structure

```
/work/training/
├── runs/
│   └── {experiment_name}/
│       ├── training_metrics.json   ← Per-step metrics
│       ├── run_config.json         ← Configuration snapshot
│       └── summary.json            ← Final summary
└── checkpoints/
    └── pi05_uavflow/
        └── {experiment_name}/
            ├── 249/                ← Checkpoint at step 250
            ├── 499/                ← Checkpoint at step 500
            └── 29999/              ← Final checkpoint
```

### training_metrics.json Format

```json
[
  {
    "step": 0,
    "type": "config",
    "config": {
      "experiment": "full-training",
      "total_steps": 30000,
      "batch_size": 4,
      "learning_rate": 0.0001,
      "timestamp": "2024-12-02T10:00:00.000000"
    }
  },
  {
    "step": 100,
    "timestamp": "2024-12-02T10:30:45.123456",
    "elapsed_seconds": 60.5,
    "loss": 0.0234,
    "learning_rate": 0.0001
  },
  {
    "step": 200,
    "timestamp": "2024-12-02T10:31:45.654321",
    "elapsed_seconds": 120.3,
    "loss": 0.0189,
    "learning_rate": 0.0001
  },
  ...
  {
    "step": 30000,
    "type": "completion",
    "status": "success",
    "total_elapsed_seconds": 7200.5,
    "final_checkpoint": "/work/training/checkpoints/pi05_uavflow/full-training/29999"
  }
]
```

### Analyzing Metrics

```bash
# Count total logged steps
cat /work/training/runs/full-training/training_metrics.json | jq 'length'

# Extract all loss values
cat /work/training/runs/full-training/training_metrics.json | jq '.[].loss'

# View latest entry
cat /work/training/runs/full-training/training_metrics.json | jq '.[-1]'

# Check if training completed successfully
cat /work/training/runs/full-training/summary.json | jq '.status'

# Get total training time
cat /work/training/runs/full-training/summary.json | jq '.total_elapsed_seconds'

# Average loss over all steps
cat /work/training/runs/full-training/training_metrics.json | \
  jq '[.[] | select(.loss != null) | .loss] | add / length'
```

## Common Task Configurations

### Pilot Test (Quick Validation)
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow-pilot \
  --experiment pilot \
  --steps 2 \
  --batch 2 \
  --save-every 1
```
**Time:** ~5 minutes
**Output:** `/work/training/runs/pilot/training_metrics.json`

### Standard Training (1 Epoch)
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment standard \
  --steps 30000 \
  --batch 4 \
  --save-every 250
```
**Time:** ~6-8 hours on A100
**Output:** `/work/training/runs/standard/training_metrics.json`

### Multi-Epoch Training
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment multi-epoch \
  --steps 90000 \
  --batch 4 \
  --save-every 250
```
**Time:** ~18-24 hours on A100

### Multi-GPU Training (2 A100s)
```bash
sbatch --gres=gpu:A100:2 -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment multi-gpu \
  --steps 60000 \
  --batch 8 \
  --save-every 250
```
**Time:** ~6-8 hours on 2 A100s
**Note:** Batch size should be divisible by 2 for even sharding

## Resuming Training

If training is interrupted, resubmit the same command:

```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment standard \
  --steps 30000 \
  --batch 4
```

The trainer will:
1. Find the last completed checkpoint
2. Restore model weights and optimizer state
3. Resume from that step
4. Continue logging metrics to the same file

**Note:** Some data may be replayed due to shuffling, but training will not restart from zero.

## Environment Variables

**Automatically set by job.sh:**
- `HF_TOKEN_PATH` - Path to HuggingFace token (~/.cache/huggingface/token)
- `HF_HOME` - HuggingFace cache directory (/work/cache/huggingface in container)
- `HF_LEROBOT_HOME` - LeRobot dataset home (/workspace/lerobot in container)

**Set by train.sbatch:**
- `SLURM_SUBMIT_DIR` - Directory where sbatch was submitted
- `SINGULARITY_CACHEDIR` - Singularity image cache
- `SINGULARITY_TMPDIR` - Singularity temporary directory

## Troubleshooting

### No metrics being logged
```bash
# Check if file exists
ls -la /work/training/runs/my-experiment/

# View metrics
cat /work/training/runs/my-experiment/training_metrics.json | jq '.'

# If empty, check training output
tail -100 slurm-*.out
```

### Training job fails to start
```bash
# Check Slurm status
squeue -u "$USER"

# View detailed error
slog  # Or manually tail slurm-JOBID.out
```

### HuggingFace token errors
```bash
# Verify token file exists
cat ~/.cache/huggingface/token

# If missing, login again
huggingface-cli login

# Check permissions
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

### GPU memory issues
```bash
# Monitor GPU during training
watch 'nvidia-smi'

# If OOM errors, reduce batch size
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow \
  --experiment smaller-batch \
  --steps 30000 \
  --batch 2  # Reduced from 4
```

### Conversion incomplete
```bash
# Wait for /work/training/runs/*/training_metrics.json to exist
# Check conversion status
ls -la /work/training/runs/

# View conversion summary
cat /work/training/runs/*/conversion_report.json | jq '.'
```

## Documentation

### Full Guides
- [../../COMPREHENSIVE_README.md](../../COMPREHENSIVE_README.md) - Complete guide covering all aspects
- [../README.md](../README.md) - HPC3 overview

### Quick References
- [QUICK_REFERENCE_TOKENS.md](QUICK_REFERENCE_TOKENS.md) - HF token setup and training commands
- [SETUP_GUIDE.md](SETUP_GUIDE.md) - Detailed setup guide

## Status

✅ **Implementation Complete:**
- Automatic JSON metrics logging
- train.sbatch uses train_with_logging.py by default
- Full documentation and troubleshooting guide
- Production-ready training pipeline

**Note:** As of the latest update, `train.sbatch` automatically uses `train_with_logging.py`, ensuring all training jobs include automatic metrics logging without any additional configuration.
