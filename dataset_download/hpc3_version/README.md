# HPC3 UAV-Flow Training Setup

**📖 START HERE:** See [../COMPREHENSIVE_README.md](../COMPREHENSIVE_README.md) for the complete guide covering all aspects of HPC3 setup and training with metrics logging.

## Quick Start

```bash
export BASE="/pub/$USER/uavflow"
export GPU_ACCOUNT=your_gpu_account
export CPU_ACCOUNT=your_cpu_account

# 1. Setup environment (one-time)
srun -p free -c 2 --mem=8G --time=02:00:00 --pty /bin/bash -i
# [Follow setup commands in COMPREHENSIVE_README.md]

# 2. Download dataset
sbatch download.sbatch

# 3. Convert to LeRobot format
sbatch convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"

# 4. Submit training (automatically logs metrics)
sbatch -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow \
  --experiment my-training

# 5. Monitor metrics
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

## Overview

This directory contains HPC3-specific tools for the complete UAV-Flow workflow:

- **download/** - Dataset download utilities
- **convert.sbatch** - Conversion job for LeRobot format
- **training/** - Training scripts and jobs with automatic metrics logging

## Key Features

✅ **Training with Automatic Metrics Logging**
- train.sbatch now uses train_with_logging.py by default
- Metrics automatically saved to JSON files
- Zero additional configuration required

✅ **Complete HPC3 Integration**
- Singularity container support
- Slurm job management
- HuggingFace Hub authentication
- Automatic checkpoint management

## Directory Structure

```
hpc3_version/
├── README.md                 (this file)
├── convert.sbatch            (conversion job)
├── training/
│   ├── README.md            (training-specific guide)
│   ├── train.sbatch         (training job - uses train_with_logging.py)
│   ├── train.py             (original training script)
│   ├── train_with_logging.py (enhanced with metrics logging)
│   ├── job.sh               (Singularity setup script)
│   ├── publish.sbatch       (model publishing job)
│   ├── QUICK_REFERENCE_TOKENS.md (HF token setup)
│   └── SETUP_GUIDE.md       (detailed setup guide)
├── download/
│   ├── README.md            (download guide)
│   └── download.sbatch      (download job)
└── environment.yml           (conda environment)
```

## Configuration

### Environment Variables

Before submitting jobs, set:

```bash
export BASE="/pub/$USER/uavflow"              # Base directory for all data
export GPU_ACCOUNT=your_gpu_account            # Slurm account for GPU partition
export CPU_ACCOUNT=your_cpu_account            # Slurm account for standard partition
export MODEL_REPO=your_hf_username/pi05-uavflow  # HuggingFace Hub destination
```

### HuggingFace Token Setup

```bash
mkdir -p ~/.cache/huggingface
huggingface-cli login
# When prompted, paste token from https://huggingface.co/settings/tokens
```

## Job Workflow

### Complete Pipeline

1. **Download** (CPU job, one-time per snapshot)
   ```bash
   sbatch download.sbatch
   ```

2. **Convert** (CPU job, 6-24 hours depending on data)
   ```bash
   sbatch convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"
   ```

3. **Train** (GPU job, 6-8 hours per epoch on A100)
   ```bash
   job=$(sbatch --parsable -A "$GPU_ACCOUNT" training/train.sbatch \
     --repo local/uavflow --experiment full-training --steps 30000 --batch 4)
   ```

4. **Publish** (CPU job, runs after training completes)
   ```bash
   sbatch -A "$CPU_ACCOUNT" --dependency="afterok:$job" \
     training/publish.sbatch uavflow-full "$MODEL_REPO"
   ```

## Training with Metrics Logging

### Automatic JSON Logging

Training automatically saves metrics:

```bash
# Submit training job
sbatch -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow \
  --experiment my-training \
  --steps 30000
```

**Output files:**
- `/work/training/runs/my-training/training_metrics.json` - Per-step metrics
- `/work/training/runs/my-training/run_config.json` - Configuration
- `/work/training/runs/my-training/summary.json` - Final summary

### Monitor Training

```bash
# Real-time metrics
watch 'tail /work/training/runs/my-training/training_metrics.json | jq "."'

# View all metrics
cat /work/training/runs/my-training/training_metrics.json | jq '.'

# Count logged steps
cat /work/training/runs/my-training/training_metrics.json | jq 'length'

# Extract loss values
cat /work/training/runs/my-training/training_metrics.json | jq '.[].loss'
```

## Documentation

### Full Guides
- [../COMPREHENSIVE_README.md](../COMPREHENSIVE_README.md) - Everything in one place
- [training/README.md](training/README.md) - Training-specific details

### Quick References
- [training/QUICK_REFERENCE_TOKENS.md](training/QUICK_REFERENCE_TOKENS.md) - HF token setup and training commands
- [training/SETUP_GUIDE.md](training/SETUP_GUIDE.md) - Detailed setup guide
- [download/README.md](download/README.md) - Download guide

## Common Tasks

### Pilot Test (10 episodes, quick)
```bash
sbatch download.sbatch  # First shard only (~5 GB)
sbatch convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow-pilot" --limit-episodes 10
sbatch -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow-pilot --experiment pilot --steps 2 --batch 2
```

### Full Training (1 epoch)
```bash
sbatch download.sbatch  # All 54 shards (~258 GB)
sbatch convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow"
sbatch -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow --experiment full --steps 30000 --batch 4
```

### Multi-GPU Training (2 A100s)
```bash
sbatch --gres=gpu:A100:2 -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow --experiment multi-gpu --steps 60000 --batch 8
```

### Resume Interrupted Training
```bash
# Same command as original; trainer will find last checkpoint and resume
sbatch -A "$GPU_ACCOUNT" training/train.sbatch \
  --repo local/uavflow --experiment full --steps 30000 --batch 4
```

## Troubleshooting

See **Troubleshooting** section in [../COMPREHENSIVE_README.md](../COMPREHENSIVE_README.md) for:
- Dataset/conversion issues
- Training issues
- HPC3-specific issues

## Status

✅ **Implementation Complete:**
- Dataset download and conversion
- Training with automatic metrics logging
- HuggingFace Hub integration
- Full documentation

**Note:** `train.sbatch` has been updated to use `train_with_logging.py` automatically for all training jobs, ensuring metrics are always logged without additional configuration.
