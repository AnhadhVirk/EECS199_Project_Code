# UAV-Flow Dataset: Download, Conversion, and Training

**📖 START HERE:** See [COMPREHENSIVE_README.md](./COMPREHENSIVE_README.md) for the complete guide covering all aspects of dataset handling, conversion, and training.

## Quick Navigation

- **[COMPREHENSIVE_README.md](./COMPREHENSIVE_README.md)** - Full guide (dataset import, conversion, HPC3 setup, training with metrics)
- **[IMPLEMENTATION_SUMMARY.md](./IMPLEMENTATION_SUMMARY.md)** - Technical details of DatasetImporter implementation
- **[QUICK_REFERENCE_TOKENS.md](./hpc3_version/training/QUICK_REFERENCE_TOKENS.md)** - Quick reference for HF tokens and training metrics
- **[examples.py](./examples.py)** - Code examples for DatasetImporter usage

## Overview

This directory contains tools for:

1. **Downloading** the UAV-Flow dataset from HuggingFace Hub
2. **Streaming** dataset rows without loading entire dataset into memory
3. **Converting** to LeRobot format for OpenPI training
4. **Training** with automatic metrics logging on HPC3

## Key Scripts

| Script | Purpose |
|--------|---------|
| `dataset_importer.py` | Download and stream UAV-Flow dataset, convert to custom episodes |
| `convert_uavflow_lerobot.py` | High-performance conversion to LeRobot v2.1 format for OpenPI |
| `hpc3_version/training/train_with_logging.py` | Training script with automatic JSON metrics logging |
| `hpc3_version/training/train.sbatch` | Slurm job for training (uses train_with_logging.py) |
| `hpc3_version/download/download.sbatch` | Slurm job for dataset download |
| `hpc3_version/convert.sbatch` | Slurm job for conversion |
| `examples.py` | Usage examples for DatasetImporter |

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
sbatch -A "$GPU_ACCOUNT" hpc3_version/training/train.sbatch \
  --repo local/uavflow \
  --experiment my-training

# 3. Monitor metrics
watch 'tail -20 /work/training/runs/my-training/training_metrics.json | jq "."'
```

## Dataset Conversion Options

### Option 1: Legacy Custom Format (DatasetImporter)
- **Script:** `dataset_importer.py`
- **Use case:** Testing, custom processing
- **Output:** JSON + PNG episodes
- **Speed:** 10-50 episodes/sec
- **Status:** ✅ Complete, includes streaming

### Option 2: OpenPI-Compatible LeRobot (convert_uavflow_lerobot.py)
- **Script:** `convert_uavflow_lerobot.py`
- **Use case:** Production training with OpenPI
- **Output:** LeRobot v2.1 Parquet dataset
- **Speed:** 20-100 episodes/sec
- **Status:** ✅ Production-ready

## Training with Metrics Logging

Training automatically records metrics to JSON files:

```bash
# Submission (uses train_with_logging.py by default)
sbatch -A gpu_account train.sbatch --repo local/uavflow --experiment test

# Outputs saved to:
# - /work/training/runs/test/training_metrics.json
# - /work/training/runs/test/run_config.json
# - /work/training/runs/test/summary.json
```

**Note:** `train.sbatch` has been updated to use `train_with_logging.py` automatically for all training jobs.

## Documentation

### Comprehensive Guides
- [COMPREHENSIVE_README.md](./COMPREHENSIVE_README.md) - Everything in one place
- [IMPLEMENTATION_SUMMARY.md](./IMPLEMENTATION_SUMMARY.md) - Technical implementation details

### Quick References
- [QUICK_REFERENCE_TOKENS.md](./hpc3_version/training/QUICK_REFERENCE_TOKENS.md) - HF token setup and training commands

### Examples & Tests
- [examples.py](./examples.py) - 5 complete usage examples
- [test_dataset_importer.py](./test_dataset_importer.py) - Unit tests
- [test_convert_uavflow_lerobot.py](./test_convert_uavflow_lerobot.py) - Converter tests

## Dataset Information

**Source:** [wangxiangyu0814/UAV-Flow](https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow)
- **Revision:** `262d4cfa1ae05d578204583414c085c88ef2cfe7`
- **Size:** ~258 GB across 54 parquet shards
- **Frames:** ~1.79 million
- **License:** CC BY-NC 4.0 (noncommercial)

## Status

✅ **All features implemented and tested:**
- Streaming without memory overhead
- Conversion to custom episodes
- Conversion to LeRobot format
- Training with automatic metrics logging
- Full documentation and examples

## Need Help?

1. **Getting started?** → [COMPREHENSIVE_README.md](./COMPREHENSIVE_README.md)
2. **Quick reference?** → [QUICK_REFERENCE_TOKENS.md](./hpc3_version/training/QUICK_REFERENCE_TOKENS.md)
3. **Code examples?** → [examples.py](./examples.py)
4. **Implementation details?** → [IMPLEMENTATION_SUMMARY.md](./IMPLEMENTATION_SUMMARY.md)
5. **Troubleshooting?** → See Troubleshooting section in COMPREHENSIVE_README.md
