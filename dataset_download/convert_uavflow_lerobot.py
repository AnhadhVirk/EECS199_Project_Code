#!/usr/bin/env python3
"""Convert UAV-Flow pose demonstrations to the LeRobot version used by OpenPI."""

import argparse
from contextlib import ExitStack
import io
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import HfApi, hf_hub_download
from PIL import Image

if __package__:
    from .dataset_importer import DatasetImporter
else:
    from dataset_importer import DatasetImporter


SOURCE = DatasetImporter.UAVFLOW_DATASET
REVISION = DatasetImporter.UAVFLOW_REVISION
FPS = DatasetImporter.UAVFLOW_FPS


class IrregularTimingError(ValueError):
    """An episode has positive but irregular frame intervals."""


class EpisodeProgress:
    def __init__(self, total_shards=None, max_episodes=0):
        self.total_shards = total_shards
        self.max_episodes = max_episodes
        self.indexed_shards = 0
        self.known_ids = set()
        self.converted = 0
        self.skipped = 0

    def index_shard(self, path):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=65536, columns=["id"]):
            self.known_ids.update(batch.column(0).to_pylist())
        self.indexed_shards += 1

    def report(self):
        processed = self.converted + self.skipped
        if self.max_episodes:
            total = self.max_episodes
            done = self.converted
            qualifier = "target"
        elif self.total_shards and self.indexed_shards:
            total = round(len(self.known_ids) * self.total_shards / self.indexed_shards)
            total = max(total, processed)
            done = processed
            qualifier = "actual" if self.indexed_shards == self.total_shards else "estimated"
        else:
            print(f"Episodes: {self.converted} converted, {self.skipped} skipped; total unknown", flush=True)
            return
        remaining = max(total - done, 0)
        filled = min(20, int(20 * done / total)) if total else 20
        print(
            f"Episodes [{'#' * filled}{'.' * (20 - filled)}] "
            f"{done}/{total} ({qualifier}); {remaining} left; "
            f"{self.converted} converted, {self.skipped} skipped",
            flush=True,
        )


def parquet_rows(paths, progress=None):
    for path in paths:
        if progress is not None:
            progress.index_shard(path)
        for batch in pq.ParquetFile(path).iter_batches(
            batch_size=8, columns=["id", "frame_idx", "image", "log"]
        ):
            yield from batch.to_pylist()


def hub_rows(progress=None):
    api = HfApi()
    files = sorted(
        name for name in api.list_repo_files(SOURCE, repo_type="dataset", revision=REVISION)
        if name.endswith(".parquet")
    )
    if not files:
        raise ValueError(f"No parquet files found in {SOURCE}@{REVISION}")
    if progress is not None:
        progress.total_shards = len(files)
    # Download one shard at a time into a private temporary directory.
    with tempfile.TemporaryDirectory(prefix="uavflow-source-") as directory:
        for name in files:
            print(f"Downloading {name}", flush=True)
            path = Path(hf_hub_download(
                SOURCE, name, repo_type="dataset", revision=REVISION, local_dir=directory
            ))
            yield from parquet_rows([path], progress)
            path.unlink()


def episode_arrays(log):
    raw = np.asarray(log["raw_logs"], dtype=np.float64)
    state = np.asarray(log["preprocessed_logs"], dtype=np.float64)
    if (raw.ndim != 2 or raw.shape[1] < 7 or len(raw) < 2
            or state.ndim != 2 or state.shape[1] < 5 or len(state) != len(raw)):
        raise ValueError("Expected matching raw/preprocessed pose logs with at least two frames")
    if not np.isfinite(raw).all() or not np.isfinite(state).all():
        raise ValueError("Pose logs contain non-finite values")
    intervals = np.diff(raw[:, 6])
    if np.any(intervals <= 0):
        raise ValueError("Pose timestamps are not strictly monotonic")
    if np.any(np.abs(intervals - 1 / FPS) > 0.12):
        raise IrregularTimingError(
            f"Frame intervals outside 5 Hz tolerance: min={intervals.min():.6f}s, "
            f"max={intervals.max():.6f}s"
        )
    yaw = np.deg2rad(raw[:, 4])
    delta = np.diff(raw[:, :3], axis=0)
    c, s = np.cos(yaw[:-1]), np.sin(yaw[:-1])
    actions = np.zeros((len(raw), 4), dtype=np.float32)
    actions[:-1, 0] = c * delta[:, 0] + s * delta[:, 1]
    actions[:-1, 1] = -s * delta[:, 0] + c * delta[:, 1]
    actions[:-1, 2] = delta[:, 2]
    dyaw = np.diff(yaw)
    actions[:-1, 3] = np.arctan2(np.sin(dyaw), np.cos(dyaw))
    return state[:, [0, 1, 2, 4]].astype(np.float32), actions


def decode_image(image):
    if isinstance(image, dict):
        if image.get("bytes") is not None:
            image = io.BytesIO(image["bytes"])
        elif image.get("path"):
            image = image["path"]
        else:
            raise ValueError("Image has neither bytes nor a path")
    with Image.open(image) as source:
        return np.asarray(source.convert("RGB"))


def spool_image(image, path):
    if isinstance(image, dict):
        if image.get("bytes") is not None:
            path.write_bytes(image["bytes"])
        elif image.get("path"):
            shutil.copyfile(image["path"], path)
        else:
            raise ValueError("Image has neither bytes nor a path")
    else:
        shutil.copyfile(image, path)


def convert(rows, output, repo_id, max_episodes=0, partial_source=False, progress=None):
    from lerobot.common.datasets.lerobot_dataset import LeRobotDataset

    output = Path(output)
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}; choose a new directory")
    if max_episodes < 0:
        raise ValueError("max_episodes must be non-negative")
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = {}
    completed = set()
    skipped = {}
    episode_ids = []
    dataset = None
    with ExitStack() as stack, tempfile.TemporaryDirectory(prefix="uavflow-frames-", dir=output.parent) as spool:
        for row in rows:
            if not isinstance(row["id"], str) or not row["id"]:
                raise ValueError("Episode ID must be a non-empty string")
            eid = row["id"]
            if eid in skipped:
                continue
            if eid in completed:
                raise ValueError(f"Duplicate frame after completed episode {eid}")
            if eid not in pending:
                log = json.loads(row["log"]) if isinstance(row["log"], str) else row["log"]
                try:
                    states, actions = episode_arrays(log)
                except IrregularTimingError as error:
                    skipped[eid] = str(error)
                    print(f"Skipped {eid}: {error}", flush=True)
                    if progress is not None:
                        progress.skipped += 1
                        progress.report()
                    continue
                instruction = log.get("instruction_unified") or log.get("instruction")
                if not isinstance(instruction, str) or not instruction.strip():
                    raise ValueError(f"Missing instruction for {eid}")
                pending[eid] = (states, actions, instruction, {}, row["log"])
            states, actions, instruction, frames, original_log = pending[eid]
            if row["log"] != original_log:
                raise ValueError(f"Inconsistent logs for episode {eid}")
            idx = row["frame_idx"]
            if not isinstance(idx, int) or idx < 0 or idx >= len(states) or idx in frames:
                raise ValueError(f"Invalid or duplicate frame index {eid}:{idx}")
            # Keep source image bytes rather than encoding each frame twice.
            if not frames:
                episode_dir = Path(tempfile.mkdtemp(prefix="episode-", dir=spool))
            else:
                episode_dir = next(iter(frames.values())).parent
            path = episode_dir / f"{idx:08d}.image"
            spool_image(row["image"], path)
            frames[idx] = path
            if len(frames) != len(states):
                continue
            image = decode_image(frames[0])
            if dataset is None:
                height, width, _ = image.shape
                dataset = LeRobotDataset.create(
                    repo_id=repo_id, root=output, fps=FPS, robot_type="uav",
                    use_videos=False, image_writer_threads=4,
                    features={
                        "observation.images.front": {
                            "dtype": "image", "shape": (height, width, 3),
                            "names": ["height", "width", "channel"],
                        },
                        "observation.state": {
                            "dtype": "float32", "shape": (4,),
                            "names": ["x", "y", "z", "yaw_deg"],
                        },
                        "action": {
                            "dtype": "float32", "shape": (4,),
                            "names": ["local_dx", "local_dy", "local_dz", "delta_yaw_rad"],
                        },
                    },
                )
                stack.callback(dataset.stop_image_writer)
            for i in range(len(states)):
                image = image if i == 0 else decode_image(frames[i])
                if tuple(image.shape) != tuple(dataset.features["observation.images.front"]["shape"]):
                    raise ValueError(f"Unexpected image dimensions in {eid}:{i}: {image.shape}")
                dataset.add_frame({
                    "observation.images.front": image,
                    "observation.state": states[i],
                    "action": actions[i],
                    "task": instruction,
                })
            dataset.save_episode()
            # LeRobot's writer retains every episode's embedded images in memory.
            dataset.hf_dataset = dataset.create_hf_dataset()
            for path in frames.values():
                path.unlink()
            episode_dir.rmdir()
            del pending[eid]
            completed.add(eid)
            episode_ids.append(eid)
            print(f"Converted {eid}: {len(states)} frames", flush=True)
            if progress is not None:
                progress.converted += 1
                progress.report()
            if max_episodes and len(completed) >= max_episodes:
                break
        else:
            if pending:
                raise ValueError(f"Incomplete episodes at end of source: {list(pending)[:10]}")
    if dataset is None or not episode_ids:
        raise ValueError("No complete episodes found")
    manifest = {
        "source": SOURCE, "revision": REVISION, "fps": FPS,
        "partial": bool(max_episodes or partial_source), "episode_ids": episode_ids,
        "skipped_irregular_timing": skipped,
    }
    (output / "conversion_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "README.md").write_text(
        "---\nlicense: cc-by-nc-4.0\ntags:\n- lerobot\n- robotics\n"
        f"source_datasets:\n- {SOURCE}\n---\n\n"
        "# UAV-Flow converted to LeRobot\n\n"
        f"Converted from [{SOURCE}](https://huggingface.co/datasets/{SOURCE}) "
        f"at revision `{REVISION}`. UAV-Flow is by Xiangyu Wang and collaborators; "
        "see the [upstream project and citations](https://github.com/buaa-colalab/UAV-Flow). "
        "The source project declares its dataset content "
        "[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/); "
        "use is noncommercial. See the upstream "
        "[licensing scope](https://github.com/buaa-colalab/UAV-Flow/blob/"
        "db77227379f07ff50eb111130b89063945459804/LICENSING.md) for exceptions.\n\n"
        "This modified dataset stores RGB images, instructions, preprocessed pose state, "
        "and local pose differences as actions in LeRobot v2.1 at nominal 5 Hz. "
        "Actions are derived from observed poses, not recorded motor commands; the "
        "last action is zero. See `conversion_manifest.json` for source episode IDs, "
        "whether the conversion is partial, and episodes excluded for irregular timing.\n"
    )
    dataset.hf_dataset = None
    return dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New dataset directory")
    parser.add_argument("--repo-id", default="anhadhv/uavflow_lerobot")
    parser.add_argument("--parquet", type=Path, nargs="+", help="Local source shards instead of Hub")
    parser.add_argument("--max-episodes", type=int, default=0, help="0 converts all available episodes")
    parser.add_argument("--push", action="store_true", help="Publish after successful conversion")
    parser.add_argument("--publish-only", action="store_true", help="Publish an existing completed conversion")
    parser.add_argument("--allow-partial-upload", action="store_true")
    parser.add_argument("--private", action="store_true", help="Create a private rather than public repository")
    args = parser.parse_args()
    if args.publish_only and (args.parquet or args.max_episodes or args.push):
        parser.error("--publish-only cannot be combined with conversion options or --push")
    if args.push and (args.max_episodes or args.parquet) and not args.allow_partial_upload:
        parser.error("Publishing a partial conversion requires --allow-partial-upload")
    if args.push or args.publish_only:
        HfApi().whoami()
    if args.publish_only:
        from lerobot.common.datasets.lerobot_dataset import LeRobotDataset

        manifest = json.loads((args.output / "conversion_manifest.json").read_text())
        if manifest["source"] != SOURCE or manifest["revision"] != REVISION:
            parser.error("The conversion manifest does not match the expected source")
        if manifest["partial"] and not args.allow_partial_upload:
            parser.error("Publishing a partial conversion requires --allow-partial-upload")
        dataset = LeRobotDataset(args.repo_id, root=args.output)
    else:
        from datasets import disable_progress_bars

        disable_progress_bars()
        progress = EpisodeProgress(
            total_shards=len(args.parquet) if args.parquet else None,
            max_episodes=args.max_episodes,
        )
        rows = parquet_rows(args.parquet, progress) if args.parquet else hub_rows(progress)
        try:
            dataset = convert(rows, args.output, args.repo_id, args.max_episodes, bool(args.parquet), progress)
        finally:
            rows.close()
    if args.push or args.publish_only:
        dataset.push_to_hub(
            private=args.private, license="cc-by-nc-4.0", tags=["lerobot", "robotics"],
            upload_large_folder=True,
        )
        print(f"Published https://huggingface.co/datasets/{args.repo_id}")


if __name__ == "__main__":
    main()
