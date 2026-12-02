# Dataset Download for UAV-Flow

**📖 START HERE:** See [../../COMPREHENSIVE_README.md](../../COMPREHENSIVE_README.md) for the complete guide covering all aspects of dataset download, conversion, and training.

## Quick Start

```bash
export BASE="/pub/$USER/uavflow"
export UAVFLOW_ENV="/pub/$USER/envs/uavflow-convert"

# 1. Setup environment (one-time)
export UAVFLOW_CONDA_MODULE=miniconda3/23.5.2
mkdir -p "$BASE/raw" "$BASE/hf-cache" "$(dirname "$UAVFLOW_ENV")"
module load "$UAVFLOW_CONDA_MODULE"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda env create -p "$UAVFLOW_ENV" -f ../environment.yml
conda activate "$UAVFLOW_ENV"
export HF_HOME="$BASE/hf-cache"

# 2. Download dataset
sbatch download.sbatch

# 3. Check progress
squeue -u "$USER"
tail -f slurm-*.log
```

## Overview

Downloads the UAV-Flow dataset from HuggingFace Hub to local storage on HPC3.

**Dataset Information:**
- **Source:** https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow
- **Size:** ~258 GB across 54 parquet shards (5-7 GB each)
- **Frames:** ~1.79 million total
- **License:** CC BY-NC 4.0 (noncommercial)

## Setup

### Environment Setup (One-time)

```bash
export BASE="/pub/$USER/uavflow"
export UAVFLOW_ENV="/pub/$USER/envs/uavflow-convert"
export UAVFLOW_CONDA_MODULE=miniconda3/23.5.2

# Create directories
mkdir -p "$BASE/raw" "$BASE/hf-cache" "$(dirname "$UAVFLOW_ENV")"

# Load Conda
module load "$UAVFLOW_CONDA_MODULE"
source "$(conda info --base)/etc/profile.d/conda.sh"

# Create environment
conda env create -p "$UAVFLOW_ENV" -f ../environment.yml

# Activate and set cache
conda activate "$UAVFLOW_ENV"
export HF_HOME="$BASE/hf-cache"
```

### Configuration

**Edit download.sbatch to control download scope:**

```bash
# Line with --max-files parameter controls how many shards to download
# Default: Downloads only first shard (~5 GB) - good for pilot/testing

# To download all 54 shards (~258 GB), change to:
# --max-files 54

# To download specific number of shards:
# --max-files 10  # First 10 shards (~50 GB)
```

## Download Commands

### Pilot Test (First Shard Only)
```bash
sbatch download.sbatch
```
**Output:** `$BASE/raw/train-00000-of-00054.parquet` (~5 GB)
**Time:** 10-30 minutes depending on network
**Use for:** Testing conversion and training pipelines

### Full Download (All 54 Shards)
```bash
# Edit download.sbatch to set --max-files 54
sbatch download.sbatch
```
**Output:** `$BASE/raw/train-*.parquet` (~258 GB)
**Time:** 4-8 hours (depending on network and worker count)
**Use for:** Full production conversion

### Resume Partial Download
```bash
# Same command as original; downloader reuses metadata and skips completed shards
sbatch download.sbatch
```
**Features:**
- Automatically detects completed shards
- Retries incomplete shards
- Resumes from last failure point

## Monitoring

### During Download

```bash
# Check job status
squeue -u "$USER"

# View detailed log
tail -f slurm-*.log

# Check downloaded files
ls -lh $BASE/raw/

# Check total size
du -sh $BASE/raw/
```

### Expected Output

```bash
# After successful download of first shard:
$ ls -lh $BASE/raw/
-rw-r--r-- 1 user lab 4.9G Dec  2 10:30 train-00000-of-00054.parquet

# After full download (54 shards):
$ ls -lh $BASE/raw/ | wc -l
54

$ du -sh $BASE/raw/
258G    /pub/user/uavflow/raw
```

### Common Issues

**Download stalls**
- Check network connectivity
- Resubmit same command to resume
- Download job automatically handles retries

**Disk full**
- Monitor `$BASE/raw/` size with `du -sh`
- Use different filesystem if needed
- Adjust `--max-workers` to control parallel downloads

**Slow download**
- Default workers: 3 (adjustable in download.sbatch)
- Increase workers for faster download (uses more bandwidth/memory)
- Check HuggingFace Hub status: https://huggingface.co/

## Next Steps

After download completes:

1. **Verify download:**
   ```bash
   # Check number of files
   ls $BASE/raw/ | wc -l
   
   # Verify file sizes are reasonable (each should be 4-7 GB)
   ls -lh $BASE/raw/ | head -5
   ```

2. **Convert to LeRobot format:**
   ```bash
   cd ../..
   sbatch convert.sbatch --input "$BASE/raw" \
     --output "$BASE/lerobot/local/uavflow"
   ```

3. **Train model:**
   ```bash
   cd training
   sbatch -A your_gpu_account train.sbatch \
     --repo local/uavflow --experiment my-training
   ```

## Download Script Details

**File:** `download.sbatch`

**Configuration Options:**

| Parameter | Default | Meaning |
|-----------|---------|---------|
| `--max-files` | 1 | Maximum shards to download (1=5GB pilot, 54=full) |
| `--max-workers` | 3 | Parallel download workers |
| `--timeout` | 300 | Timeout per download attempt (seconds) |

**Recommended Settings:**

| Use Case | max-files | max-workers | Time |
|----------|-----------|-------------|------|
| Pilot/Test | 1 | 3 | 10-30 min |
| Small batch | 10 | 3 | 1-2 hours |
| Full dataset | 54 | 3-8 | 4-24 hours |

## Environment Variables

**Set by download.sbatch:**
- `BASE` - Root directory for data (`/pub/$USER/uavflow`)
- `UAVFLOW_ENV` - Conda environment location
- `HF_HOME` - HuggingFace cache directory
- `SLURM_SUBMIT_DIR` - Directory where sbatch was submitted

**Used by HuggingFace Hub:**
- `HF_HOME` - Cache location for downloaded files
- `HF_TOKEN_PATH` - Path to authentication token (if needed)

## Troubleshooting

### "Connection timeout" error
- HuggingFace Hub may be temporarily unavailable
- Resubmit same command to resume
- Download script automatically retries

### "No space left on device"
- Check available disk space: `df -h $BASE/`
- Use different filesystem if needed
- Reduce `--max-workers` to free up temporary buffer space

### "File already exists" error
- Download script skips already-downloaded shards
- Safe to resubmit same command

### Slow transfer rates
- Check network connectivity: `ping huggingface.co`
- Try increasing `--max-workers` (more parallel downloads)
- Download at different time to avoid peak hours

### Download not starting
- Check HPC3 network access
- Verify Slurm job status: `squeue -u "$USER"`
- View job error: `tail -100 slurm-*.out`
- Ensure conda environment is properly created

## Performance Benchmarks

| Scenario | Speed | Time (Full Dataset) |
|----------|-------|-------------------|
| Single worker (1) | ~20 MB/s | 3-4 hours |
| 3 workers (default) | ~50 MB/s | 1-2 hours |
| 8 workers (maximum) | ~100 MB/s | 30-60 min |

**Factors affecting speed:**
- HuggingFace Hub bandwidth (varies by time/location)
- HPC3 network connectivity
- Local disk I/O speed
- Number of parallel workers

## Documentation

### Full Guides
- [../../COMPREHENSIVE_README.md](../../COMPREHENSIVE_README.md) - Complete guide covering all aspects
- [../README.md](../README.md) - HPC3 overview

### Related Scripts
- [../convert.sbatch](../convert.sbatch) - Convert to LeRobot format
- [../training/train.sbatch](../training/train.sbatch) - Training job
- [../environment.yml](../environment.yml) - Conda dependencies

## Status

✅ **Implementation Complete:**
- Automatic download with retry
- Resumable from interruption
- Configurable shard count and workers
- Full progress monitoring
- Production-ready

## 5. Use the result in v2-train

Copy the **completed** `local/uavflow` directory to your training machine. For example, if the dataset sits at `/workspace/lerobot/local/uavflow`, run the following as the trainer user, with the kit available in the current directory. The pilot can be checked by substituting `local/uavflow-pilot`. The Hugging Face cache path must be writable and have room for the Arrow cache.

```bash
export HF_LEROBOT_HOME=/workspace/lerobot
export HF_DATASETS_CACHE=/workspace/hf-datasets-cache
/opt/openpi/.venv/bin/python uavflow_policy.py local/uavflow
```

The check uses the actual LeRobot reader, looks up a prompt, and loads a ten-step action window. Expect an RGB image of shape `(224, 224, 3)` and actions of shape `(10, 4)`. The reader constructs windows when it samples training frames. The conversion stores each action once.

**Register the full-fine-tuning config.** Copy `uavflow_policy.py` into `/opt/openpi/src/openpi/policies/` in your writable OpenPI checkout. In `src/openpi/training/config.py`, add `from openpi.policies import uavflow_policy` with the imports and add this entry inside the existing `_CONFIGS` list.

```python
TrainConfig(
    name="pi05_uavflow",
    model=pi0_config.Pi0Config(pi05=True, action_horizon=10, discrete_state_input=True),
    data=SimpleDataConfig(
        repo_id="local/uavflow",
        base_config=DataConfig(action_sequence_keys=("action",), prompt_from_task=True),
        data_transforms=uavflow_policy.data_transforms,
    ),
    weight_loader=weight_loaders.CheckpointWeightLoader(
        "gs://openpi-assets/checkpoints/pi05_base/params"
    ),
),
```

This configuration loads the π0.5 base parameters with all parameters trainable, and uses the front image for `base_0_rgb`. Both absent wrist views are masked. The adapter maps `action` to `actions`; the standard model transforms pad four physical dimensions to the model width. The stored actions already represent deltas. Use the matching state convention (including yaw in degrees) when supplying policy inputs.

**Install the generated normalization assets and start training.** The converter computes state and action means, standard deviations, and exact empirical 1st/99th percentiles from the pose arrays. Action statistics account for overlapping training windows and the repeated final action in padded windows. The default horizon is 10 actions, or two seconds of motion at 5 Hz. This avoids a second image pass for normalization.

```bash
cd /opt/openpi
mkdir -p assets/pi05_uavflow/local/uavflow
cp "$HF_LEROBOT_HOME/local/uavflow/meta/openpi/norm_stats.json" \
   assets/pi05_uavflow/local/uavflow/norm_stats.json
.venv/bin/python scripts/train.py pi05_uavflow --exp-name=uavflow-full
```

Choose batch size and sharding for the training GPUs in your allocation. If you change the horizon in the config, set `--action-horizon` to match during conversion. If you change action or state transforms after conversion, regenerate the assets using `.venv/bin/python scripts/compute_norm_stats.py --config-name pi05_uavflow`. The stock script estimates percentiles with histograms, so its numbers can differ slightly from the exact percentiles. Copy training assets from the full training dataset for the full run.

[Target OpenPI revision](https://github.com/Physical-Intelligence/openpi/tree/215abfb217dbac7d5f1273282331b9b1866c0479) · [Pinned LeRobot reader](https://github.com/huggingface/lerobot/blob/0cf864870cf29f4738d3ade893e6fd13fbd7cdb5/lerobot/common/datasets/lerobot_dataset.py)
