# HPC3 Training Scripts

HPC3-specific tools for the UAV-Flow dataset workflow. For complete setup and usage, see [../README.md](../README.md).

## Quick Start

```bash
export BASE="/pub/$USER/uavflow"
export GPU_ACCOUNT=your_gpu_account

# 1. Download dataset
sbatch download/download.sbatch

# 2. Convert to LeRobot format
sbatch convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"

# 3. Train with automatic metrics logging
sbatch -A "$GPU_ACCOUNT" training/train.sbatch --repo local/uavflow --experiment my-training

# 4. Monitor metrics
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

## Directory Structure

| Path | Purpose |
|------|---------|
| `download/download.sbatch` | Dataset download job |
| `convert.sbatch` | Conversion to LeRobot format |
| `training/train.sbatch` | Training job (uses train_with_logging.py) |
| `training/train_with_logging.py` | Training with automatic metrics logging |
| `training/job.sh` | Singularity setup |
| `environment.yml` | Conda dependencies |

## Workflow

**1. Download** → **2. Convert** → **3. Train** → **4. Publish** (optional)

All steps are documented in the main [README.md](../README.md).

## Key Features

✅ Training automatically logs metrics to JSON files
✅ Singularity container integration on HPC3
✅ Automatic checkpoint management and resumption
✅ HuggingFace Hub integration
✅ Enhanced convert.sbatch with error diagnostics

## Common Issues

**Conversion fails with "different inputs or conversion options":**

This happens when a previous conversion attempt left a stale `.inprogress` marker.

```bash
# Clean up and retry
rm -rf "$BASE/lerobot/local/uavflow.inprogress"
sbatch convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"
```

For complete troubleshooting, see [../README.md](../README.md#troubleshooting).
