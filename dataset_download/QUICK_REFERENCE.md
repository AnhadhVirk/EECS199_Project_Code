# Dataset Importer - Quick Reference Guide

## Installation

```bash
pip install numpy pillow datasets huggingface-hub pyarrow
```

## Basic Usage

### Download Dataset
```python
from dataset_download.dataset_importer import DatasetImporter

importer = DatasetImporter("UAVFlow")
path = importer.downloadDataset("/tmp/uavflow_data")
```

### Stream Dataset
```python
# From HuggingFace Hub
for row in importer.streamDataset():
    print(row["id"], row["frame_idx"])

# From local parquet files
for row in importer.streamDataset(parquetFiles=["local.parquet"]):
    process(row)
```

### Convert to LeRobot
```python
# Full conversion
report = importer.convertToLeRobot("/output")
print(f"Converted: {len(report['converted'])} episodes")

# With options
report = importer.convertToLeRobot(
    outputDir="/output",
    sourceFrame="enu-ccw",      # or "neu-compass"
    fps=5,                       # 1-5 Hz
    maxEpisodes=100,             # 0 = all
    instructionKey="instruction_unified"
)
```

## API Reference

### DatasetImporter Class

#### Constructor
```python
importer = DatasetImporter(datasetName, datasetPath=None)
```
- `datasetName`: "UAVFlow", "Indoor UAV", or "Clover4"
- `datasetPath`: Optional path to downloaded data

#### Methods

**`downloadDataset(outputDir) -> Path`**
- Download dataset files
- Returns path to downloaded files

**`streamDataset(parquetFiles=None) -> Iterator[dict]`**
- Stream dataset rows without loading to memory
- Each row has: id, frame_idx, image, log
- `parquetFiles`: List of local parquet files (optional)

**`convertToLeRobot(outputDir, sourceFrame="enu-ccw", maxEpisodes=0, fps=5, instructionKey="instruction_unified", parquetFiles=None) -> dict`**
- Convert UAVFlow to LeRobot format
- Returns conversion report with keys:
  - `converted`: List of successful episodes
  - `already_present`: Existing episodes
  - `incomplete`: Partial episodes

## Output Structure

```
<output_dir>/
├── <episode_id>/
│   ├── episode.json          # Metadata with kinematics
│   ├── 000000.png           # Frame images
│   ├── 000001.png
│   └── ...
├── conversion_report.json    # Summary statistics
└── .pending/                # Incomplete episodes (if any)
```

## Coordinate Frames

| Frame | Position | Yaw | Use Case |
|-------|----------|-----|----------|
| `"enu-ccw"` | East-North-Up | CCW from East (rad) | Default, most applications |
| `"neu-compass"` | North-East-Up | Compass heading (deg) | Source data in compass coords |

## Common Patterns

### Convert First 100 Episodes
```python
report = importer.convertToLeRobot(
    "/output",
    maxEpisodes=100
)
```

### Resample to 2 Hz
```python
report = importer.convertToLeRobot(
    "/output",
    fps=2
)
```

### Process Local Data
```python
report = importer.convertToLeRobot(
    "/output",
    parquetFiles=[
        "/data/shard_1.parquet",
        "/data/shard_2.parquet"
    ]
)
```

### Custom Streaming
```python
count = 0
for row in importer.streamDataset():
    image = row["image"]
    log_data = row["log"]
    # Custom processing
    count += 1
    if count >= 1000:
        break
```

## Error Handling

### "Stale partial conversion" error
```python
import shutil
shutil.rmtree("/output/.pending")
# Retry conversion
```

### "No complete episodes converted"
- Ensure input data is valid
- Check frame indices are sequential
- Verify minimum 2 frames per episode

### NotImplementedError
- Streaming/conversion only for UAVFlow
- Other datasets raise NotImplementedError

## Performance Tips

1. **First Run**: Use `maxEpisodes=10` to test
2. **Large Datasets**: Stream from local parquet files (faster)
3. **Memory**: Processing is memory-efficient (constant ~200MB)
4. **Interrupting**: Safe to interrupt, resume with same command
5. **Network**: Hub streaming is efficient with built-in retries

## File Locations

| File | Purpose |
|------|---------|
| `dataset_importer.py` | Main implementation |
| `README.md` | Full documentation |
| `API_DOCUMENTATION.md` | Complete API reference |
| `examples.py` | 5 worked examples |
| `IMPLEMENTATION_SUMMARY.md` | Technical details |

## Example Workflow

```python
from dataset_download.dataset_importer import DatasetImporter
from pathlib import Path

# 1. Create importer
importer = DatasetImporter("UAVFlow")

# 2. Convert with progress
report = importer.convertToLeRobot(
    Path("/data/uavflow_lerobot"),
    fps=5
)

# 3. Check results
print(f"✓ Converted: {len(report['converted'])}")
print(f"⚠ Incomplete: {len(report['incomplete'])}")

# 4. Use converted episodes
output_dir = Path("/data/uavflow_lerobot")
for episode_dir in sorted(output_dir.glob("*/episode.json")):
    print(f"Episode: {episode_dir.parent.name}")
```

## Features

✅ Streaming - Process without loading entire dataset  
✅ Memory Efficient - Constant memory usage  
✅ Robust - Handles incomplete episodes gracefully  
✅ Flexible - Multiple coordinate frames and sampling rates  
✅ Well-Documented - Complete API reference and examples  
✅ Backward Compatible - Original API unchanged  

## See Also

- `API_DOCUMENTATION.md` - Complete method signatures and options
- `examples.py` - 5 detailed worked examples
- `README.md` - Full feature overview
- `IMPLEMENTATION_SUMMARY.md` - Technical architecture
