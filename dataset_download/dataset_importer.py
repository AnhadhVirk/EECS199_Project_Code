"""Download the source data used by the UAV dataset pipeline."""

import json
import shutil
from enum import Enum
from pathlib import Path
from typing import Iterator, Optional

import numpy as np
from huggingface_hub import hf_hub_download, snapshot_download


class DatasetImporter:
    class _Dataset(Enum):
        UAVFLOW = "uavflow"
        INDOOR_UAV = "indooruav"
        CLOVER4 = "clover4"

    # UAVFlow constants
    UAVFLOW_DATASET = "wangxiangyu0814/UAV-Flow"
    UAVFLOW_REVISION = "262d4cfa1ae05d578204583414c085c88ef2cfe7"
    UAVFLOW_FPS = 5

    def __init__(self, datasetName: str, datasetPath: Optional[str | Path] = None):
        """
        Initialize the importer.
        
        Args:
            datasetName: Name of the dataset to import
            datasetPath: Optional path to previously downloaded dataset files
        """
        normalizedName = datasetName.lower().replace(" ", "").replace("-", "").replace("_", "")
        try:
            self._dataset = self._Dataset(normalizedName)
        except ValueError as error:
            raise ValueError(
                f"Unknown dataset {datasetName!r}; choose UAVFlow, Indoor UAV, or Clover4"
            ) from error
        self._datasetPath = Path(datasetPath) if datasetPath else None

    def downloadDataset(self, outputDir: str | Path) -> Path:
        """Download source files to outputDir and return their path."""
        if self._dataset == self._Dataset.CLOVER4:
            raise NotImplementedError("Clover4 downloading is not implemented")
        if self._dataset == self._Dataset.INDOOR_UAV:
            return Path(
                hf_hub_download(
                    repo_id="ml-resources/Indoor_UAV",
                    repo_type="dataset",
                    filename="vla_ins.zip",
                    revision="a567c4e45de779e2650e005217aa363c1f4117f4",
                    local_dir=outputDir,
                )
            )
        if self._dataset == self._Dataset.UAVFLOW:
            return Path(
                snapshot_download(
                    repo_id=self.UAVFLOW_DATASET,
                    repo_type="dataset",
                    revision=self.UAVFLOW_REVISION,
                    allow_patterns=["*.parquet"],
                    local_dir=outputDir,
                )
            )
        
        raise ValueError(f"Unhandled dataset {self._dataset}")

    def streamDataset(self, parquetFiles: Optional[list[str]] = None) -> Iterator[dict]:
        """
        Stream dataset rows without loading entire dataset into memory.
        
        Args:
            parquetFiles: Optional list of local parquet file paths to stream from.
                         If not provided, streams from HuggingFace Hub.
        
        Yields:
            Dictionary rows from the dataset
        """
        from datasets import Image, load_dataset
        
        if self._dataset != self._Dataset.UAVFLOW:
            raise NotImplementedError(f"Streaming not implemented for {self._dataset.value}")
        
        if parquetFiles:
            ds = load_dataset(
                "parquet",
                data_files=parquetFiles,
                split="train",
                streaming=True
            )
        else:
            ds = load_dataset(
                self.UAVFLOW_DATASET,
                revision=self.UAVFLOW_REVISION,
                split="train",
                streaming=True
            )
        
        ds = ds.cast_column("image", Image(decode=False))
        
        for row in ds:
            yield row

    def convertToLeRobot(
        self,
        outputDir: str | Path,
        sourceFrame: str = "enu-ccw",
        maxEpisodes: int = 0,
        fps: int = 5,
        instructionKey: str = "instruction_unified",
        parquetFiles: Optional[list[str]] = None,
    ) -> dict:
        """
        Convert UAVFlow to the legacy custom episode format using streaming.

        This is not a LeRobot dataset. Use convert_uavflow_lerobot.py for
        OpenPI-compatible LeRobot output.
        
        Args:
            outputDir: Directory to write LeRobot-formatted episodes
            sourceFrame: Coordinate frame interpretation ("neu-compass" or "enu-ccw")
            maxEpisodes: Maximum episodes to convert (0 = all)
            fps: Frames per second for resampling (1-5)
            instructionKey: Which instruction field to use
            parquetFiles: Optional local parquet files; if None, streams from Hub
        
        Returns:
            Dictionary with conversion report
        """
        if self._dataset != self._Dataset.UAVFLOW:
            raise NotImplementedError(
                f"LeRobot conversion not implemented for {self._dataset.value}"
            )
        
        return self._convertUAVFlowRows(
            self.streamDataset(parquetFiles),
            outputDir,
            sourceFrame,
            maxEpisodes,
            fps,
            instructionKey,
        )

    @staticmethod
    def _convertUAVFlowRows(
        rows: Iterator[dict],
        output: str | Path,
        sourceFrame: str,
        maxEpisodes: int = 0,
        fps: int = 5,
        instructionKey: str = "instruction_unified",
    ) -> dict:
        """
        Convert streamed UAVFlow rows to canonical episodes.
        
        Args:
            rows: Iterator of row dictionaries from streaming dataset
            output: Output directory for episodes
            sourceFrame: Coordinate frame ("neu-compass" or "enu-ccw")
            maxEpisodes: Maximum episodes (0 = all)
            fps: Frames per second (must be 1-5)
            instructionKey: Instruction field name
        
        Returns:
            Conversion report dictionary
        """
        from PIL import Image as PILImage
        
        if not 0 < fps <= 5:
            raise ValueError(
                "UAV-Flow is approximately 5 Hz; converter forbids invented higher-rate observations"
            )
        
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        
        pending, done = {}, set()
        report = {
            "dataset": DatasetImporter.UAVFLOW_DATASET,
            "revision": DatasetImporter.UAVFLOW_REVISION,
            "source_frame": sourceFrame,
            "converted": [],
            "already_present": [],
            "incomplete": {},
        }
        
        spool = output / ".pending"
        if spool.exists():
            raise FileExistsError(
                f"Stale partial conversion at {spool}; inspect/remove it before restarting"
            )
        spool.mkdir()
        
        try:
            for row in rows:
                eid = str(row["id"])
                if eid in done:
                    continue
                
                episode_path = output / DatasetImporter._safe_id(eid) / "episode.json"
                if episode_path.exists():
                    done.add(eid)
                    report["already_present"].append(eid)
                    continue
                
                if eid not in pending:
                    log = (
                        json.loads(row["log"])
                        if isinstance(row["log"], str)
                        else row["log"]
                    )
                    raw = np.asarray(log["raw_logs"], dtype=np.float64)
                    if raw.ndim != 2 or raw.shape[1] < 7 or len(raw) < 2:
                        raise ValueError(f"Unexpected raw_logs schema for {eid}")
                    
                    directory = spool / DatasetImporter._safe_id(eid)
                    directory.mkdir(parents=True, exist_ok=True)
                    pending[eid] = {
                        "log": log,
                        "raw": raw,
                        "indices": set(),
                        "directory": directory,
                    }
                
                episode = pending[eid]
                idx = int(row["frame_idx"])
                if idx < 0 or idx >= len(episode["raw"]) or idx in episode["indices"]:
                    raise ValueError(f"Invalid/duplicate frame index {eid}:{idx}")
                
                # Save image
                img = row["image"]
                if hasattr(img, 'convert'):
                    img_rgb = img.convert('RGB')
                else:
                    img_rgb = PILImage.open(img).convert('RGB')
                img_rgb.save(episode["directory"] / f"{idx:06d}.png")
                episode["indices"].add(idx)
                
                if len(episode["indices"]) != len(episode["raw"]):
                    continue
                
                # Process complete episode
                raw, log = episode["raw"], episode["log"]
                times = raw[:, 6]
                
                if sourceFrame == "neu-compass":
                    positions = raw[:, [1, 0, 2]]
                    yaw = DatasetImporter._wrap_angle(
                        np.pi / 2 - np.deg2rad(raw[:, 4])
                    )
                elif sourceFrame == "enu-ccw":
                    positions, yaw = raw[:, :3], DatasetImporter._wrap_angle(
                        np.deg2rad(raw[:, 4])
                    )
                else:
                    raise ValueError(f"Unknown source_frame: {sourceFrame}")
                
                queries = DatasetImporter._sample_grid(times[0], times[-1], fps)
                indices = DatasetImporter._nearest_indices(times, queries, tolerance=0.12)
                p = DatasetImporter._interpolate(
                    times, positions, queries, max_gap=0.45
                )
                y = DatasetImporter._wrap_angle(
                    DatasetImporter._interpolate(
                        times, np.unwrap(yaw), queries, max_gap=0.45
                    )
                )
                
                instruction = log.get(instructionKey) or log.get("instruction")
                
                DatasetImporter._save_episode(
                    output,
                    eid,
                    instruction,
                    queries,
                    p,
                    y,
                    [episode["directory"] / f"{i:06d}.png" for i in indices],
                    fps=fps,
                    provenance={
                        "source": DatasetImporter.UAVFLOW_DATASET,
                        "revision": DatasetImporter.UAVFLOW_REVISION,
                        "source_frame": sourceFrame,
                        "raw_frames": len(raw),
                        "velocity_source": "causal_pose_difference",
                    },
                )
                
                report["converted"].append(
                    {"id": eid, "frames": len(queries), "path": str(output / DatasetImporter._safe_id(eid))}
                )
                print(f"Converted {eid}: {len(queries)} frames", flush=True)
                
                shutil.rmtree(episode["directory"])
                del pending[eid]
                done.add(eid)
                
                if maxEpisodes and len(report["converted"]) >= maxEpisodes:
                    break
        finally:
            report["incomplete"] = {
                key: {
                    "received": len(value["indices"]),
                    "expected": len(value["raw"])
                }
                for key, value in pending.items()
            }
            
            DatasetImporter._write_json(output / "conversion_report.json", report)
            
            if not pending:
                spool.rmdir()
            else:
                print(
                    f"Incomplete episodes excluded. See {output / 'conversion_report.json'}; spool retained."
                )
        
        if not report["converted"] and not report["already_present"]:
            raise ValueError("No complete episodes converted")
        
        return report

    @staticmethod
    def _safe_id(value: str) -> str:
        """Sanitize identifier for filesystem use."""
        return value.replace("/", "_").replace("\\", "_")

    @staticmethod
    def _write_json(path: Path, obj: dict) -> None:
        """Write object to JSON file atomically."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
        temporary.replace(path)

    @staticmethod
    def _wrap_angle(angle: np.ndarray) -> np.ndarray:
        """Wrap angle to [-pi, pi]."""
        return np.arctan2(np.sin(angle), np.cos(angle))

    @staticmethod
    def _sample_grid(start: float, end: float, fps: int) -> np.ndarray:
        """Generate uniform time grid."""
        num_samples = max(2, int(np.ceil((end - start) * fps)) + 1)
        return np.linspace(start, end, num_samples)

    @staticmethod
    def _nearest_indices(
        times: np.ndarray, queries: np.ndarray, tolerance: float
    ) -> np.ndarray:
        """Find nearest indices for query times."""
        indices = np.searchsorted(times, queries)
        indices = np.clip(indices, 0, len(times) - 1)
        
        for i, (idx, query) in enumerate(zip(indices, queries)):
            if idx > 0 and abs(times[idx - 1] - query) < abs(times[idx] - query):
                indices[i] = idx - 1
            
            if abs(times[indices[i]] - query) > tolerance:
                raise ValueError(
                    f"No frame within {tolerance}s of query time {query}; "
                    f"nearest is {times[indices[i]]}"
                )
        
        return indices

    @staticmethod
    def _interpolate(
        times: np.ndarray,
        values: np.ndarray,
        queries: np.ndarray,
        max_gap: float
    ) -> np.ndarray:
        """Linear interpolation with gap checking."""
        result = np.interp(queries, times, values, left=np.nan, right=np.nan)
        
        for i, query in enumerate(queries):
            idx = np.searchsorted(times, query)
            idx = np.clip(idx, 1, len(times) - 1)
            
            gap = times[idx] - times[idx - 1]
            if gap > max_gap:
                raise ValueError(
                    f"Gap of {gap}s exceeds max_gap {max_gap}s at query {query}"
                )
        
        return result

    @staticmethod
    def _save_episode(
        output: Path,
        episode_id: str,
        instruction: str,
        times: np.ndarray,
        positions: np.ndarray,
        yaws: np.ndarray,
        image_paths: list,
        fps: int,
        provenance: dict,
    ) -> Path:
        """Save episode in canonical format."""
        episode_dir = output / DatasetImporter._safe_id(episode_id)
        episode_dir.mkdir(parents=True, exist_ok=True)
        
        # Save images
        for src, idx in zip(image_paths, range(len(times))):
            if src.exists():
                dst = episode_dir / f"{idx:06d}.png"
                shutil.copy2(src, dst)
        
        # Compute velocities via causal differences
        velocities = np.zeros((len(times) - 1, 3))
        dt = np.diff(times)
        velocities = np.diff(positions, axis=0) / dt[:, np.newaxis]
        
        # Pad with last velocity for final frame
        velocities = np.vstack([velocities, velocities[-1:]])
        
        # Compute yaw rates
        yaw_diffs = np.diff(yaws)
        yaw_diffs = np.where(np.abs(yaw_diffs) > np.pi, yaw_diffs - np.sign(yaw_diffs) * 2 * np.pi, yaw_diffs)
        yaw_rates = yaw_diffs / dt
        yaw_rates = np.hstack([yaw_rates, yaw_rates[-1:]])
        
        # Build episode metadata
        episode_data = {
            "fps": fps,
            "timestamp": float(times[0]),
            "duration": float(times[-1] - times[0]),
            "num_frames": len(times),
            "instruction": instruction or "No instruction provided",
            "action_names": ["forward_m", "left_m", "up_m", "ccw_yaw_rad"],
            "state_names": [
                "forward_velocity_m_s",
                "left_velocity_m_s",
                "up_velocity_m_s",
                "yaw_rad"
            ],
            "provenance": provenance,
            "frames": [
                {
                    "time": float(t),
                    "image": f"{i:06d}.png",
                    "state": {
                        "forward_velocity_m_s": float(velocities[i, 0]),
                        "left_velocity_m_s": float(velocities[i, 1]),
                        "up_velocity_m_s": float(velocities[i, 2]),
                        "yaw_rad": float(yaws[i])
                    },
                    "action": {
                        "forward_m": 0.0,
                        "left_m": 0.0,
                        "up_m": 0.0,
                        "ccw_yaw_rad": float(yaw_rates[i])
                    }
                }
                for i, t in enumerate(times)
            ]
        }
        
        episode_json = episode_dir / "episode.json"
        DatasetImporter._write_json(episode_json, episode_data)
        
        return episode_dir
