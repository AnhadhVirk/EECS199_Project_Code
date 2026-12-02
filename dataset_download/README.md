# UAV-Flow Dataset: Download, Conversion, and Training Guide

Complete guide for downloading UAV-Flow dataset, converting to LeRobot format, and training OpenPI models on HPC3.

## Quick Start

### Local Dataset Processing
```python
from dataset_importer import DatasetImporter

importer = DatasetImporter("UAVFlow")

# Stream from HuggingFace Hub
for row in importer.streamDataset():
    process_row(row)

# Convert to episodes (streaming)
report = importer.convertToLeRobot("/output/episodes", maxEpisodes=100)
print(f"Converted {len(report['converted'])} episodes")
```

### HPC3 Training with Metrics
```bash
# 1. Setup (one-time)
export GPU_ACCOUNT=your_gpu_account
mkdir -p ~/.cache/huggingface
huggingface-cli login

# 2. Submit training (automatically logs metrics to JSON)
sbatch hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment my-training

# 3. Monitor metrics
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

---

## Dataset Import and Streaming

### DatasetImporter API

Located in: `dataset_importer.py`

#### Class: DatasetImporter

**Initialization:**
```python
importer = DatasetImporter("UAVFlow")  # Case-insensitive
```

Supported datasets: `"UAVFlow"`, `"Indoor UAV"`, `"Clover4"`

#### Method: downloadDataset(outputDir)

Download source dataset files to a directory.

```python
path = importer.downloadDataset("/tmp/uavflow_data")
```

#### Method: streamDataset(parquetFiles=None)

Stream rows from dataset without loading entire dataset into memory.

**Returns:** `Iterator[dict]` - Row dictionaries

**Usage:**
```python
# Stream from HuggingFace Hub
for row in importer.streamDataset():
    episode_id = row["id"]
    image = row["image"]

# Stream from local parquet files
for row in importer.streamDataset(parquetFiles=["local1.parquet"]):
    process_row(row)
```

#### Method: convertToLeRobot(...)

Convert UAVFlow to custom episode format using streaming.

**Signature:**
```python
def convertToLeRobot(
    self,
    outputDir: str | Path,
    sourceFrame: str = "enu-ccw",
    maxEpisodes: int = 0,
    fps: int = 5,
    instructionKey: str = "instruction_unified",
    parquetFiles: Optional[list[str]] = None,
) -> dict:
```

**Parameters:**
- `outputDir`: Directory for episode output
- `sourceFrame`: `"enu-ccw"` (default) or `"neu-compass"`
- `maxEpisodes`: Max episodes to convert (0 = all)
- `fps`: Frames per second for resampling (1-5)
- `instructionKey`: Instruction field name
- `parquetFiles`: Optional local parquet files

**Example:**
```python
report = importer.convertToLeRobot(
    outputDir="/tmp/episodes",
    sourceFrame="enu-ccw",
    maxEpisodes=1000,
    fps=5
)
print(f"Converted: {len(report['converted'])}")
```

**Output:** Each episode saved as `episode_id/` with `000000.png`, `000001.png`, ..., `episode.json`

### Examples

See `examples.py` for complete examples:
1. Stream and convert from Hub
2. Stream from local parquet files
3. Custom streaming iteration
4. Different coordinate frames
5. Different sampling rates

---

## LeRobot Conversion

### High-Performance OpenPI-Compatible Conversion

Located in: `convert_uavflow_lerobot.py`

This tool creates a LeRobot **v2.1** dataset compatible with OpenPI JAX trainer.

**Key features:**
- Direct parquet parsing (much faster than DatasetImporter)
- OpenPI-native LeRobot format output
- Parallel image processing
- Optimal for production conversions

#### Usage

```bash
# View all options
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py --help

# Smoke test: convert first episode
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-smoke --max-episodes 1

# Full conversion
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-lerobot
```

#### Output Schema

| LeRobot Field | Meaning |
|---|---|
| `observation.images.front` | RGB frame (224×224, aspect-preserving padding) |
| `observation.state` | Position (m) and yaw (degrees) relative to first frame |
| `action` | Translation in current yaw-aligned local frame (m), plus yaw delta (rad) |
| `task_index` | Instruction lookup key |
| `timestamp` | Seconds from episode start at 5 Hz nominal rate |
| `episode_index`, `frame_index`, `index` | Sequential indices |

#### Publication

```bash
# Login once (interactive)
/opt/openpi/.venv/bin/huggingface-cli login

# Convert and publish
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-lerobot \
  --repo-id your_username/uavflow \
  --push
```

---

## HPC3 Setup and Training

### 1. Environment Setup (One-Time)

Extract the training kit on HPC3:

```bash
export BASE="/pub/$USER/uavflow"
export GPU_ACCOUNT=your_gpu_account
export CPU_ACCOUNT=your_cpu_account

# Request interactive compute node
srun -p free -c 2 --mem=8G --time=02:00:00 --pty /bin/bash -i

# Set up Conda environment
export UAVFLOW_ENV="/pub/$USER/envs/uavflow-convert"
export UAVFLOW_CONDA_MODULE=miniconda3/23.5.2
mkdir -p "$BASE/raw" "$BASE/hf-cache" "$(dirname "$UAVFLOW_ENV")"
module load "$UAVFLOW_CONDA_MODULE"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda env create -p "$UAVFLOW_ENV" -f environment.yml
conda activate "$UAVFLOW_ENV"
export HF_HOME="$BASE/hf-cache"
```

### 2. Download Dataset

```bash
# Pilot (first shard, ~5 GB)
sbatch hpc3_version/download/download.sbatch

# Full (all 54 shards, ~258 GB)
# Edit download.sbatch to change --max-files parameter
```

### 3. Convert to LeRobot Format

```bash
# Pilot conversion (10 episodes)
sbatch hpc3_version/convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow-pilot" --limit-episodes 10

# Full conversion
sbatch hpc3_version/convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow"
```

### 4. Prepare Training Runtime

```bash
export BASE="/pub/$USER/uavflow"
module load singularity
mkdir -p "$BASE"/{singularity-cache,singularity-tmp}
export SINGULARITY_CACHEDIR="$BASE/singularity-cache"
export SINGULARITY_TMPDIR="$BASE/singularity-tmp"

# Pull training image
singularity pull "$BASE/v2-train.sif" docker://anhadhv/clover-suite:v2-train

# Verify
singularity exec "$BASE/v2-train.sif" \
  /opt/openpi/.venv/bin/python -c 'import jax, openpi; print(jax.__version__)'
```

### 5. Configure HuggingFace Authentication

```bash
# Get token from https://huggingface.co/settings/tokens
# Create token with "read" or "write" permission

# Login on HPC3
mkdir -p ~/.cache/huggingface
huggingface-cli login
# When prompted, paste your HF token

# Verify
cat ~/.cache/huggingface/token
# Should show token starting with "hf_"

# Set permissions
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

---

## Training with Metrics Logging

### Overview

Training automatically records all metrics to JSON files for analysis. **train.sbatch uses train_with_logging.py by default.**

**Key Features:**
✅ Automatic JSON metric logging (no configuration needed)
✅ Training uses `train_with_logging.py` by default
✅ Metrics saved per step to `/work/training/runs/{experiment}/`
✅ Graceful handling of interruptions
✅ Configuration snapshot and final summary

### Submission

```bash
export GPU_ACCOUNT=your_gpu_account

# Standard training (1 epoch on converted full dataset)
sbatch -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment full-training \
  --steps 30000 \
  --batch 4 \
  --save-every 250
```

**train.sbatch automatically uses train_with_logging.py** - all metrics logged to JSON files automatically.

### Monitor Training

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

### Analyzing Metrics

```bash
# Count total logged steps
cat /work/training/runs/full-training/training_metrics.json | jq 'length'

# Extract all loss values
cat /work/training/runs/full-training/training_metrics.json | jq '.[].loss'

# View latest entry
cat /work/training/runs/full-training/training_metrics.json | jq '.[-1]'

# Average loss over all steps
cat /work/training/runs/full-training/training_metrics.json | \
  jq '[.[] | select(.loss != null) | .loss] | add / length'
```

### Common Configurations

**Pilot (quick test):**
```bash
sbatch -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow-pilot \
  --experiment pilot \
  --steps 2 \
  --batch 2
```

**Standard training (1 epoch):**
```bash
sbatch -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment standard \
  --steps 30000 \
  --batch 4
```

**Multi-GPU (2 A100s):**
```bash
sbatch --gres=gpu:A100:2 -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment multi-gpu \
  --steps 60000 \
  --batch 8
```

### Resuming Training

If training is interrupted, resubmit the same command:

```bash
sbatch -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment full-training \
  --steps 30000 \
  --batch 4
```

The trainer will find the last checkpoint and resume from that step.

### Publishing Model (Optional)

After training completes:

```bash
export CPU_ACCOUNT=your_cpu_account
export MODEL_REPO=your_hf_username/pi05-uavflow

sbatch -A "$CPU_ACCOUNT" hpc3_version/training/publish.sbatch uavflow-full "$MODEL_REPO"
```

---

## Troubleshooting

### Dataset/Conversion Issues

**"No frame within tolerance" Error**
- **Cause:** Missing frames in source data
- **Solution:** Check dataset integrity, try with smaller maxEpisodes

**"Stale partial conversion" Error**
- **Cause:** Incomplete run from before
- **Solution:** `rm -rf /path/to/output/.pending` and retry

**"Gap exceeds max_gap" Error**
- **Cause:** Sparse timestamps
- **Solution:** Contact dataset authors or adjust max_gap

### Training Issues

**Token not found error**
```bash
ls -la ~/.cache/huggingface/token
huggingface-cli login  # If not found
```

**Permission denied on token file**
```bash
chmod 600 ~/.cache/huggingface/token
chmod 700 ~/.cache/huggingface
```

**No metrics being logged**
```bash
grep "train_with_logging" hpc3_version/training/train.sbatch
ls -la /work/training/runs/my-experiment/
cat /work/training/runs/my-experiment/training_metrics.json | jq '.'
```

**GPU not found error**
```bash
sinfo -p gpu
squeue -u "$USER"
tail -100 slurm-*.out
```

### HPC3-Specific Issues

**Job times out:** Request more time with `#SBATCH --time=HH:MM:SS`

**Singularity pull fails:** Set `SINGULARITY_CACHEDIR` to larger disk, check network

**Module not found:**
```bash
module avail miniconda3
module load miniconda3/23.5.2
```

### Conversion error: "different inputs or conversion options in .inprogress"

This error means a previous conversion attempt left a stale `.inprogress` marker with different parameters. The converter has safety checks to prevent mixing configurations.

**Symptoms:**
```
convert_uavflow.py: error: different inputs or conversion options in /path/to/dataset.inprogress; choose another output
```

**Check conversion status anytime:**
```bash
# Use the diagnostic tool to check and get specific recovery instructions
cd hpc3_version
bash check_conversion_status.sh "$BASE/lerobot/local/uavflow"
```

**Quick fix (Option 1 - Clean up and retry):**
```bash
# Remove the stale marker
rm -rf "$BASE/lerobot/local/uavflow.inprogress"

# Retry the conversion with same parameters
sbatch hpc3_version/convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"
```

**Quick fix (Option 2 - Use different output path):**
```bash
# Use new output directory
sbatch hpc3_version/convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow-retry-2"
```

**Prevention:**
- Use consistent `--input` and conversion parameters for same `--output`
- Different parameters? Use different `--output` path
- If parameters change, clean up `.inprogress` before retrying

The updated `convert.sbatch` now detects this error proactively and suggests solutions before failing. Use `check_conversion_status.sh` anytime to understand the current state.

---

## Performance Benchmarks

### Dataset Streaming
- **Network:** ~50-100 MB/s (HuggingFace Hub bandwidth)
- **Local parquet:** ~100-500 rows/sec
- **Memory:** O(1) relative to dataset size

### Conversion Speed
- **Legacy (DatasetImporter):** 10-50 episodes/sec
- **High-performance (convert_uavflow_lerobot):** 20-100 episodes/sec
- **Temporary space:** 5-7 GB per shard

### Training Speed
- **Pilot (10 episodes):** ~5 minutes
- **Full dataset (1.79M frames):** ~6-8 hours per epoch on A100
- **Multi-GPU:** Linear scaling with 2 A100s

---

## File References

### Core Scripts
- `dataset_importer.py` - Dataset streaming and conversion API
- `convert_uavflow_lerobot.py` - High-performance LeRobot converter
- `hpc3_version/training/train.py` - Original training script
- `hpc3_version/training/train_with_logging.py` - Training with metrics logging
- `hpc3_version/training/train.sbatch` - Slurm training job
- `hpc3_version/download/download.sbatch` - Dataset download job
- `hpc3_version/convert.sbatch` - Conversion job
- `hpc3_version/training/job.sh` - Singularity setup script
- `hpc3_version/training/publish.sbatch` - Model publishing job
- `examples.py` - Usage examples for DatasetImporter

### Tests
- `test_dataset_importer.py` - DatasetImporter unit tests
- `test_convert_uavflow_lerobot.py` - Converter tests

---

## References

- **UAVFlow Dataset:** https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow
- **LeRobot:** https://huggingface.co/spaces/lerobot/LeRobot
- **OpenPI:** https://github.com/Physical-Intelligence/openpi
- **HPC3:** https://rcic.uci.edu/hpc3/
- **Singularity:** https://docs.sylabs.io/

---

**Status:** ✅ Complete and Production-Ready
