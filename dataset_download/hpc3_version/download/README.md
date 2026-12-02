# Dataset Download for UAV-Flow

Download UAV-Flow dataset from HuggingFace Hub to HPC3. For complete setup and usage, see [../README.md](../README.md).

## Quick Start

```bash
export BASE="/pub/$USER/uavflow"

# 1. Setup environment (one-time)
export UAVFLOW_ENV="/pub/$USER/envs/uavflow-convert"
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

## Dataset Information

- **Source:** https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow
- **Size:** ~258 GB across 54 parquet shards (5-7 GB each)
- **Frames:** ~1.79 million total
- **License:** CC BY-NC 4.0 (noncommercial)

## Configuration

Edit `download.sbatch` to control download scope:

| Setting | Use Case | Size | Time |
|---------|----------|------|------|
| `--max-files 1` | Pilot/Test | ~5 GB | 10-30 min |
| `--max-files 10` | Small batch | ~50 GB | 1-2 hours |
| `--max-files 54` | Full dataset | ~258 GB | 4-8 hours |

## Download Commands

### Pilot Test (First Shard Only)
```bash
sbatch download.sbatch
```

### Full Download (All 54 Shards)
Edit `download.sbatch` to change `--max-files 1` to `--max-files 54`, then:
```bash
sbatch download.sbatch
```

### Resume Partial Download
```bash
# Same command as original; downloader reuses metadata and skips completed shards
sbatch download.sbatch
```

## Monitoring

```bash
# Check job status
squeue -u "$USER"

# View detailed log
tail -f slurm-*.log

# Check downloaded files
ls -lh $BASE/raw/

# Total size
du -sh $BASE/raw/
```

## Expected Output

After successful download:

```bash
# First shard only (~5 GB):
$ ls -lh $BASE/raw/
-rw-r--r-- 1 user lab 4.9G Dec  2 10:30 train-00000-of-00054.parquet

# Full download (54 shards):
$ ls $BASE/raw/ | wc -l
54

$ du -sh $BASE/raw/
258G
```

## Next Steps

After download completes:

1. Convert to LeRobot format: `sbatch ../convert.sbatch ...`
2. Train model: `sbatch ../training/train.sbatch ...`

See [../README.md](../README.md) for complete pipeline.
