# Dataset Importer - Implementation Summary

## Overview
The `dataset_importer.py` module has been significantly enhanced to support streaming datasets and implement full LeRobot format conversion for UAVFlow.

## Key Features Added

### 1. **Streaming Dataset Support** (`streamDataset` method)
- Enables memory-efficient processing of large datasets without loading everything into RAM
- Supports both HuggingFace Hub datasets and local parquet files
- Returns an iterator of dataset rows
- Only implemented for UAVFlow (NotImplementedError for other datasets)

**Usage:**
```python
importer = DatasetImporter("UAVFlow")
for row in importer.streamDataset():
    # Process row...
    pass

# Or with local parquet files:
for row in importer.streamDataset(parquetFiles=["local1.parquet", "local2.parquet"]):
    pass
```

### 2. **LeRobot Conversion** (`convertToLeRobot` method)
Complete implementation of UAVFlow to LeRobot format conversion with the following features:

- **Streaming Processing**: Processes rows one at a time without loading entire dataset
- **Coordinate Frame Support**: Supports both "neu-compass" and "enu-ccw" coordinate frames
- **Temporal Resampling**: Resample trajectories to specified FPS (1-5 Hz)
- **Image Preservation**: Saves images in canonical format for each frame
- **Kinematic Computation**: Automatically computes velocities and yaw rates
- **Robust Error Handling**: Validates data integrity and handles incomplete episodes

**Parameters:**
- `outputDir`: Directory to write LeRobot-formatted episodes
- `sourceFrame`: "neu-compass" or "enu-ccw" (default: "enu-ccw")
- `maxEpisodes`: Maximum episodes to convert, 0 = all (default: 0)
- `fps`: Frames per second for resampling, 1-5 (default: 5)
- `instructionKey`: Which instruction field to use (default: "instruction_unified")
- `parquetFiles`: Optional list of local parquet files

**Returns:** Dictionary with conversion report containing:
- `converted`: List of successfully converted episodes
- `already_present`: Episodes that already exist in output
- `incomplete`: Partial episodes that couldn't be completed
- `dataset`, `revision`, `source_frame`: Metadata about the conversion

**Example:**
```python
importer = DatasetImporter("UAVFlow")
report = importer.convertToLeRobot(
    "/path/to/output",
    sourceFrame="enu-ccw",
    fps=5,
    maxEpisodes=1000
)
print(f"Converted {len(report['converted'])} episodes")
```

### 3. **Helper Methods** (Static methods)

#### `_convertUAVFlowRows`
Core conversion logic that processes streamed rows into canonical episodes. Handles:
- Episode assembly from multiple rows (frames)
- Temporal interpolation and resampling
- Coordinate frame transformation
- Velocity calculation via causal pose differences

#### `_safe_id`
Sanitizes episode IDs for filesystem compatibility

#### `_write_json`
Atomic JSON file writing to prevent partial writes

#### `_wrap_angle`
Wraps angles to [-π, π] range for numerical stability

#### `_sample_grid`
Generates uniform time grids for resampling

#### `_nearest_indices`
Finds closest frames within tolerance for resampling queries

#### `_interpolate`
Performs linear interpolation with gap detection to ensure temporal continuity

#### `_save_episode`
Saves complete episode with:
- Frame images (PNG format)
- Episode metadata (episode.json)
- Computed kinematics (velocities, yaw rates)
- Provenance information

## Episode Output Format

Each episode is saved as a directory with the following structure:
```
<episode_id>/
├── episode.json          # Episode metadata with kinematic data
├── 000000.png           # Frame images
├── 000001.png
└── ...
```

**episode.json structure:**
```json
{
  "fps": 5,
  "timestamp": 1234567890.0,
  "duration": 10.5,
  "num_frames": 53,
  "instruction": "Fly forward 5 meters",
  "action_names": ["forward_m", "left_m", "up_m", "ccw_yaw_rad"],
  "state_names": ["forward_velocity_m_s", "left_velocity_m_s", "up_velocity_m_s", "yaw_rad"],
  "provenance": {
    "source": "wangxiangyu0814/UAV-Flow",
    "revision": "262d4cfa...",
    "source_frame": "enu-ccw",
    "raw_frames": 53,
    "velocity_source": "causal_pose_difference"
  },
  "frames": [
    {
      "time": 1234567890.0,
      "image": "000000.png",
      "state": {
        "forward_velocity_m_s": 0.5,
        "left_velocity_m_s": 0.0,
        "up_velocity_m_s": 0.1,
        "yaw_rad": 0.0
      },
      "action": {
        "forward_m": 0.0,
        "left_m": 0.0,
        "up_m": 0.0,
        "ccw_yaw_rad": 0.01
      }
    },
    ...
  ]
}
```

## Changes to Constructor

- Added optional `datasetPath` parameter to support pre-downloaded datasets
- Maintains backward compatibility with existing code

## Conversion Report

The conversion process produces a `conversion_report.json` in the output directory:
```json
{
  "dataset": "wangxiangyu0814/UAV-Flow",
  "revision": "262d4cfa...",
  "source_frame": "enu-ccw",
  "converted": [
    {"id": "episode_1", "frames": 50, "path": "episode_1_path"},
    ...
  ],
  "already_present": ["episode_2", ...],
  "incomplete": {
    "episode_3": {"received": 20, "expected": 50},
    ...
  }
}
```

## Robustness Features

1. **Partial Conversion Recovery**: Uses a `.pending` spool directory to track in-progress episodes, allowing resume capabilities
2. **Duplicate Detection**: Skips episodes that are already converted
3. **Data Validation**: 
   - Checks raw log format (must be 2D array with 7+ columns)
   - Validates frame indices
   - Detects temporal gaps exceeding tolerance
4. **Error Handling**: 
   - Graceful handling of incomplete episodes
   - Detailed error messages with context
   - Preserves partial conversion state for debugging

## Testing

Updated test suite includes:
- Download functionality tests (preserved from original)
- Streaming dataset tests
- LeRobot conversion tests
- Error condition tests

## Backward Compatibility

All existing functionality is preserved:
- `downloadDataset()` works as before
- Previous test cases still pass
- API additions are non-breaking

## Dependencies

Required packages:
- `numpy`: Numerical computations
- `pillow` (PIL): Image processing
- `datasets`: HuggingFace Datasets library
- `huggingface_hub`: Hub interaction
- `pyarrow`: Parquet file support (required by datasets)
