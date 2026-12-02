# Training with Automatic Metrics Logging

Training configuration and execution on HPC3. For complete setup and usage, see [../README.md](../README.md).

## Quick Start

```bash
export GPU_ACCOUNT=your_gpu_account

# 1. Setup HuggingFace token (one-time)
mkdir -p ~/.cache/huggingface
huggingface-cli login

# 2. Submit training (automatically logs metrics)
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow --experiment my-training --steps 30000 --batch 4

# 3. Monitor metrics
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

## Files

| File | Purpose |
|------|---------|
| `train.sbatch` | Slurm job script (uses train_with_logging.py by default) |
| `train_with_logging.py` | Training with automatic JSON metrics logging |
| `train.py` | Original training script (reference only) |
| `job.sh` | Singularity container setup |
| `publish.sbatch` | Model publishing to HuggingFace Hub |

## Metrics Output

Training automatically logs metrics to:
- `/work/training/runs/{experiment}/training_metrics.json` - Per-step metrics
- `/work/training/runs/{experiment}/run_config.json` - Configuration
- `/work/training/runs/{experiment}/summary.json` - Final summary

## Analyzing Metrics

```bash
# Count logged steps
cat /work/training/runs/my-training/training_metrics.json | jq 'length'

# Extract loss values
cat /work/training/runs/my-training/training_metrics.json | jq '.[].loss'

# Average loss
cat /work/training/runs/my-training/training_metrics.json | \
  jq '[.[] | select(.loss != null) | .loss] | add / length'

# View latest entry
cat /work/training/runs/my-training/training_metrics.json | jq '.[-1]'
```

## Common Configurations

### Pilot (Quick Test)
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow-pilot --experiment pilot --steps 2 --batch 2
```

### Standard Training (1 Epoch)
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow --experiment standard --steps 30000 --batch 4
```

### Multi-GPU (2 A100s)
```bash
sbatch --gres=gpu:A100:2 -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow --experiment multi-gpu --steps 60000 --batch 8
```

## Resuming Training

If training is interrupted, resubmit the same command:

```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow --experiment standard --steps 30000 --batch 4
```

The trainer will find the last checkpoint and resume from that step.

## Publishing Model

After training completes:

```bash
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_hf_username/pi05-uavflow

sbatch -A "$CPU_ACCOUNT" publish.sbatch uavflow-full "$MODEL_REPO"
```

## Troubleshooting

**HuggingFace token errors:**
```bash
cat ~/.cache/huggingface/token
huggingface-cli login  # If not found
chmod 600 ~/.cache/huggingface/token
```

**No metrics being logged:**
```bash
ls -la /work/training/runs/my-training/
cat /work/training/runs/my-training/training_metrics.json | jq '.'
tail -100 slurm-*.out
```

**GPU memory issues:**
```bash
sbatch -A "$GPU_ACCOUNT" train.sbatch \
  --repo local/uavflow --experiment smaller-batch --batch 2
```

For complete troubleshooting, see [../README.md](../README.md).
