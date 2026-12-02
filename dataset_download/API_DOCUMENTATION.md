# DatasetImporter API Documentation

## Class: `DatasetImporter`

Main interface for downloading and converting datasets with streaming support.

### Class Attributes

```python
UAVFLOW_DATASET = "wangxiangyu0814/UAV-Flow"
UAVFLOW_REVISION = "262d4cfa1ae05d578204583414c085c88ef2cfe7"
UAVFLOW_FPS = 5
```

### Constructor

```python
DatasetImporter(datasetName: str, datasetPath: Optional[str | Path] = None)
```

**Parameters:**
- `datasetName` (str): Name of dataset to import. Accepts:
  - "UAVFlow", "uavflow", "uav-flow", "uav_flow"
  - "Indoor UAV", "indooruav", "indoor-uav", etc.
  - "Clover4", "clover4", "clover-4"
- `datasetPath` (Optional[str | Path]): Path to previously downloaded dataset files

**Raises:**
- `ValueError`: If dataset name is not recognized

**Example:**
```python
importer = DatasetImporter("UAVFlow")
importer2 = DatasetImporter("Indoor UAV", "/path/to/data")
```

---

## Methods

### `downloadDataset(outputDir: str | Path) -> Path`

Download source dataset files to the specified directory.

**Parameters:**
- `outputDir` (str | Path): Directory where files will be downloaded

**Returns:**
- `Path`: Path to the downloaded dataset files

**Raises:**
- `NotImplementedError`: For Clover4 datasets
- Network errors if download fails

**Example:**
```python
importer = DatasetImporter("UAVFlow")
path = importer.downloadDataset("/tmp/uavflow_data")
print(path)  # /tmp/uavflow_data
```

---

### `streamDataset(parquetFiles: Optional[list[str]] = None) -> Iterator[dict]`

Stream dataset rows without loading entire dataset into memory.

**Parameters:**
- `parquetFiles` (Optional[list[str]]): List of local parquet file paths. If None, streams from HuggingFace Hub.

**Returns:**
- `Iterator[dict]`: Iterator yielding row dictionaries with keys:
  - `id` (str): Episode ID
  - `frame_idx` (int): Frame index within episode
  - `image` (PIL.Image | bytes): Image data
  - `log` (str | dict): JSON log data containing raw_logs array

**Raises:**
- `NotImplementedError`: If dataset is not UAVFlow

**Example:**
```python
importer = DatasetImporter("UAVFlow")

# Stream from Hub
for row in importer.streamDataset():
    episode_id = row["id"]
    frame_idx = row["frame_idx"]
    image = row["image"]
    log = row["log"]
    print(f"Episode {episode_id}, frame {frame_idx}")

# Stream from local files
for row in importer.streamDataset(parquetFiles=["local1.parquet"]):
    pass
```

---

### `convertToLeRobot(outputDir: str | Path, sourceFrame: str = "enu-ccw", maxEpisodes: int = 0, fps: int = 5, instructionKey: str = "instruction_unified", parquetFiles: Optional[list[str]] = None) -> dict`

Convert UAVFlow dataset to LeRobot canonical format using streaming.

**Parameters:**
- `outputDir` (str | Path): Directory to write LeRobot-formatted episodes
- `sourceFrame` (str): Coordinate frame interpretation:
  - `"neu-compass"`: North-East-Up with compass heading (degrees)
  - `"enu-ccw"`: East-North-Up with counter-clockwise yaw (radians)
  - Default: `"enu-ccw"`
- `maxEpisodes` (int): Maximum episodes to convert (0 = all). Default: 0
- `fps` (int): Frames per second for resampling, must be 1-5. Default: 5
- `instructionKey` (str): Which instruction field to use:
  - `"instruction_unified"`: Try this first, fallback to "instruction"
  - `"instruction"`: Direct instruction field
  - Default: `"instruction_unified"`
- `parquetFiles` (Optional[list[str]]): Local parquet files to convert. If None, streams from Hub.

**Returns:**
- `dict`: Conversion report with structure:
  ```python
  {
      "dataset": str,                    # Dataset identifier
      "revision": str,                   # Git revision used
      "source_frame": str,               # Coordinate frame used
      "converted": [                     # Successfully converted episodes
          {
              "id": str,                 # Episode ID
              "frames": int,             # Number of frames
              "path": str                # Path to episode directory
          },
          ...
      ],
      "already_present": [str, ...],     # Episodes that already existed
      "incomplete": {                    # Partial episodes (incomplete frames)
          "episode_id": {
              "received": int,           # Frames received
              "expected": int            # Total frames needed
          },
          ...
      }
  }
  ```

**Raises:**
- `NotImplementedError`: If dataset is not UAVFlow
- `ValueError`: 
  - If fps is not in range 1-5
  - If sourceFrame is unknown
  - If no complete episodes can be converted
- `FileExistsError`: If stale conversion directory exists

**Example:**
```python
importer = DatasetImporter("UAVFlow")

# Full conversion from Hub
report = importer.convertToLeRobot(
    outputDir="/output/uavflow_lerobot",
    sourceFrame="enu-ccw",
    fps=5
)

# Partial conversion with local files
report = importer.convertToLeRobot(
    outputDir="/output/subset",
    sourceFrame="neu-compass",
    maxEpisodes=100,
    fps=2,
    parquetFiles=["data/shard_1.parquet", "data/shard_2.parquet"]
)

print(f"Converted: {len(report['converted'])} episodes")
print(f"Failed: {len(report['incomplete'])} episodes")
```

---

## Static Helper Methods

### `_safe_id(value: str) -> str`
Sanitizes identifiers for filesystem compatibility.

### `_write_json(path: Path, obj: dict) -> None`
Atomically writes JSON data to file.

### `_wrap_angle(angle: np.ndarray) -> np.ndarray`
Wraps angles to [-π, π] range.

### `_sample_grid(start: float, end: float, fps: int) -> np.ndarray`
Generates uniform time grid for resampling.

### `_nearest_indices(times: np.ndarray, queries: np.ndarray, tolerance: float) -> np.ndarray`
Finds nearest frame indices for query times.

### `_interpolate(times: np.ndarray, values: np.ndarray, queries: np.ndarray, max_gap: float) -> np.ndarray`
Performs linear interpolation with gap detection.

### `_save_episode(output: Path, episode_id: str, instruction: str, times: np.ndarray, positions: np.ndarray, yaws: np.ndarray, image_paths: list, fps: int, provenance: dict) -> Path`
Saves complete episode with computed kinematics.

### `_convertUAVFlowRows(rows: Iterator[dict], output: str | Path, sourceFrame: str, maxEpisodes: int = 0, fps: int = 5, instructionKey: str = "instruction_unified") -> dict`
Core conversion logic for streaming rows.

---

## Output Format

Each converted episode is saved as a directory structure:

```
<episode_id>/
├── episode.json              # Episode metadata and kinematics
├── 000000.png               # First frame
├── 000001.png               # Second frame
└── ...
conversion_report.json       # Summary of conversion process
.pending/                    # Temporary directory for incomplete episodes
```

### episode.json Schema

```json
{
  "fps": 5,
  "timestamp": 1234567890.123,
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
      "time": 1234567890.123,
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

---

## Error Handling

The converter is designed to be robust:

1. **Partial Conversion Recovery**: Uses `.pending` spool directory for in-progress episodes
2. **Duplicate Avoidance**: Skips episodes already in output
3. **Data Validation**: Checks raw log format, frame indices, and temporal continuity
4. **Detailed Reporting**: Provides comprehensive report of success/failure breakdown
5. **Graceful Degradation**: Continues processing even when individual episodes fail

---

## Performance Considerations

- **Memory**: Streams rows one-at-a-time, maintaining constant memory usage regardless of dataset size
- **Network**: Uses HuggingFace streaming API for efficient Hub access
- **I/O**: Writes episodes incrementally; can be safely interrupted and resumed
- **CPU**: Processing is single-threaded; temporal operations are vectorized with NumPy

---

## Dependencies

Required packages:
- `numpy>=2.0`: Numerical computations
- `pillow>=10.0`: Image processing
- `datasets>=5.0`: HuggingFace Datasets
- `huggingface_hub>=0.17`: Hub API access
- `pyarrow>=10.0`: Parquet file support

Install with:
```bash
pip install numpy pillow datasets huggingface-hub pyarrow
```

---

## Backward Compatibility

The enhanced implementation maintains full backward compatibility:
- Original methods unchanged
- New methods are additions
- Existing test cases continue to pass
