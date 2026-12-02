#!/usr/bin/env python3
"""Convert UAV-Flow real-world Parquet shards to a local LeRobot v2.1 image dataset."""
import argparse
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from dataclasses import dataclass, field
import fcntl
import io
import json
from itertools import groupby
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from datasets import Features, Image as HFImage, Sequence, Value
import numpy as np
from PIL import Image, ImageOps
import pyarrow as pa
import pyarrow.parquet as pq

IMAGE = "observation.images.front"
STATE = "observation.state"
ACTION = "action"
FPS = 5
CHUNK = 1000
DATA_PATH = "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet"
SCALARS = dict(timestamp="float32", frame_index="int64", episode_index="int64",
               index="int64", task_index="int64")
SCHEMA = Features({IMAGE: HFImage(), STATE: Sequence(Value("float32"), length=4),
                   ACTION: Sequence(Value("float32"), length=4),
                   **{k: Value(v) for k, v in SCALARS.items()}}).arrow_schema


def out_path(root, idx):
    return root / DATA_PATH.format(episode_chunk=idx // CHUNK, episode_index=idx)


def json_line(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":"), ensure_ascii=False)


def atomic_lines(path, rows):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            print(json_line(row), file=f)
    os.replace(tmp, path)


def pose_labels(log):
    # Subtract world coordinates in float64. Eastings/northings can exceed 3e6.
    raw = np.asarray(log["raw_logs"], dtype=np.float64)
    rel = np.asarray(log["preprocessed_logs"], dtype=np.float64)
    if (raw.ndim != 2 or rel.ndim != 2 or min(raw.shape[1], rel.shape[1]) < 5
            or len(raw) == 0 or len(raw) != len(rel)):
        raise ValueError("inconsistent raw/preprocessed pose shapes")
    world = raw[:, [0, 1, 2, 4]]
    state = rel[:, [0, 1, 2, 4]].astype("float32")
    if not (np.isfinite(world).all() and np.isfinite(state).all()):
        raise ValueError("non-finite pose")
    yaw = np.deg2rad(world[:, 3])
    c, s = np.cos(yaw[:-1]), np.sin(yaw[:-1])
    dx, dy, dz = np.diff(world[:, :3], axis=0).T
    action = np.zeros_like(state)
    action[:-1] = np.column_stack((c * dx + s * dy, -s * dx + c * dy, dz,
                                   (np.diff(yaw) + np.pi) % (2 * np.pi) - np.pi))
    if not np.isfinite(action).all():
        raise ValueError("non-finite action")
    return state, action


@dataclass
class Episode:
    source: str
    idx: int
    start: int
    task: int
    state: np.ndarray
    action: np.ndarray
    seen: bytearray
    count: int = 0


@dataclass
class Plan:
    episodes: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)
    tasks: dict = field(default_factory=dict)
    frames: int = 0


def index_shards(files, args):
    plan = Plan()
    skipped = set()
    complete = 0
    for path in files:
        with pq.ParquetFile(path) as pf:
            missing = {"id", "frame_idx", "image", "log"} - set(pf.schema_arrow.names)
            if missing:
                raise ValueError(f"{path}: missing columns {sorted(missing)}")
            for rg in range(pf.num_row_groups):
                ids = set()
                for batch in pf.iter_batches(row_groups=[rg], batch_size=128,
                                             columns=["id", "frame_idx", "log"], use_threads=False):
                    for row, (key, t) in enumerate(zip(batch.column(0).to_pylist(),
                                                       batch.column(1).to_pylist())):
                        if key in skipped:
                            continue
                        if key not in plan.episodes:
                            if args.limit_episodes and len(plan.episodes) == args.limit_episodes:
                                continue
                            if not isinstance(key, str) or not key.strip():
                                raise ValueError(f"{path}: invalid trajectory id {key!r}")
                            try:
                                log = json.loads(batch.column(2)[row].as_py())
                                state, action = pose_labels(log)
                                primary = args.instruction_field
                                alternate = "instruction_unified" if primary == "instruction" else "instruction"
                                task = log.get(primary)
                                if not isinstance(task, str) or not task.strip():
                                    task = log.get(alternate)
                                    if not isinstance(task, str) or not task.strip():
                                        skipped.add(key)
                                        print(f"Skipping {key}: both instructions empty ({path.name})", flush=True)
                                        continue
                                    print(f"Using {alternate} for {key} ({path.name})", flush=True)
                            except (KeyError, TypeError, ValueError) as exc:
                                raise ValueError(f"{path}, episode {key}: {exc}") from exc
                            task_idx = plan.tasks.setdefault(task.strip(), len(plan.tasks))
                            plan.episodes[key] = Episode(key, len(plan.episodes), plan.frames, task_idx,
                                                          state, action, bytearray(len(state)))
                            plan.frames += len(state)
                        ep = plan.episodes[key]
                        if not isinstance(t, int) or not 0 <= t < len(ep.seen) or ep.seen[t]:
                            raise ValueError(f"{path}, episode {key}: invalid or duplicate frame {t}")
                        ep.seen[t] = 1
                        ep.count += 1
                        ids.add(key)
                        if ep.count == len(ep.seen):
                            complete += 1
                if ids:
                    plan.groups.append((path, rg, ids))
                if args.limit_episodes and complete == args.limit_episodes:
                    return plan
        print(f"Indexed {path.name}: {complete:,} complete trajectories so far", flush=True)
    for ep in plan.episodes.values():
        if ep.count != len(ep.state):
            raise ValueError(f"{ep.source}: found {ep.count}/{len(ep.state)} frames; check input shards")
    if not plan.frames:
        raise ValueError("no trajectories found")
    return plan


class PendingFrames:
    """Usually a small RAM buffer; spill interleaved/incomplete episodes to node-local disk."""
    def __init__(self, db, budget):
        self.db = db
        self.budget = budget
        self.used = 0
        self.ram = defaultdict(list)
        self.spilled = set()
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute("CREATE TABLE frames (ep INTEGER, t INTEGER, img BLOB, PRIMARY KEY (ep,t)) WITHOUT ROWID")

    def add(self, ep, t, img):
        self.ram[ep].append((t, img))
        self.used += len(img)
        if self.used > self.budget:
            with self.db:
                for key, frames in self.ram.items():
                    self.db.executemany("INSERT INTO frames VALUES (?,?,?)",
                                        ((key, n, blob) for n, blob in frames))
            self.spilled.update(self.ram)
            self.ram.clear()
            self.used = 0

    def take(self, ep):
        frames = self.ram.pop(ep, [])
        self.used -= sum(len(blob) for _, blob in frames)
        if ep in self.spilled:
            frames.extend(self.db.execute("SELECT t,img FROM frames WHERE ep=?", (ep,)))
            with self.db:
                self.db.execute("DELETE FROM frames WHERE ep=?", (ep,))
            self.spilled.remove(ep)
        return sorted(frames, key=lambda pair: pair[0])


def prepare_image(blob, size):
    with Image.open(io.BytesIO(blob)) as im:
        if im.format == "JPEG" and im.mode == "RGB" and im.size == (size, size):
            return blob, im.histogram()
        # Preserve camera aspect ratio and centre the image with black padding.
        rgb = ImageOps.pad(im.convert("RGB"), (size, size), method=Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=90)
    data = buf.getvalue()
    with Image.open(io.BytesIO(data)) as stored:
        return data, stored.histogram()


def numeric_stats(a):
    a = a.reshape(len(a), -1)
    return {"min": a.min(axis=0).tolist(), "max": a.max(axis=0).tolist(),
            "mean": a.mean(axis=0, dtype=np.float64).tolist(),
            "std": a.std(axis=0, dtype=np.float64).tolist(), "count": [len(a)]}


def image_stats(hist, n):
    bins = np.arange(256, dtype=np.float64) / 255
    freq = hist / hist.sum(axis=1, keepdims=True)
    avg = freq @ bins
    nonzero = hist > 0
    values = {"min": bins[nonzero.argmax(axis=1)], "max": bins[255 - nonzero[:, ::-1].argmax(axis=1)],
              "mean": avg, "std": np.sqrt((freq * (bins - avg[:, None])**2).sum(axis=1))}
    return {**{k: v.reshape(3, 1, 1).tolist() for k, v in values.items()}, "count": [n]}


def write_episode(root, ep, frames, size):
    n = len(ep.state)
    if len(frames) != n:
        raise ValueError(f"{ep.source}: expected {n} images, got {len(frames)}")
    hist = np.zeros((3, 256), dtype=np.int64)
    images = []
    for i, (t, blob) in enumerate(frames):
        if i != t:
            raise ValueError(f"{ep.source}: missing frame {i}")
        try:
            encoded, counts = prepare_image(blob, size)
        except (OSError, ValueError) as exc:
            raise ValueError(f"{ep.source}, frame {t}: image decoding failed") from exc
        images.append({"bytes": encoded, "path": None})
        hist += np.asarray(counts).reshape(3, 256)
    t = np.arange(n, dtype=np.int64)
    nums = {STATE: ep.state, ACTION: ep.action, "timestamp": (t / FPS).astype("float32"),
            "frame_index": t, "index": t + ep.start, "episode_index": np.full_like(t, ep.idx),
            "task_index": np.full_like(t, ep.task)}
    stats = {k: numeric_stats(v) for k, v in nums.items()}
    stats[IMAGE] = image_stats(hist, n)
    cols = {k: (pa.FixedSizeListArray.from_arrays(pa.array(v.ravel()), 4) if v.ndim == 2
                else pa.array(v)) for k, v in nums.items()}
    table = pa.table({IMAGE: images, **cols}, schema=SCHEMA)
    path = out_path(root, ep.idx)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    with pq.ParquetWriter(tmp, SCHEMA, compression="zstd", compression_level=1,
                          use_dictionary=["episode_index", "task_index"], write_statistics=list(nums)) as writer:
        writer.write_table(table)
        writer.add_key_value_metadata({"uavflow.stats": json_line(stats), "uavflow.id": ep.source})
    os.replace(tmp, path)


def write_data(plan, work, args, pending):
    done = set()
    for path in (work / "data").glob("chunk-*/episode_*.parquet"):
        done.add(int(path.stem.split("_")[-1]))
    print(f"{len(done):,} completed episode files on disk", flush=True)
    counts = defaultdict(int)
    futures = set()

    def reap():
        ready, _ = wait(futures, return_when=FIRST_COMPLETED)
        for future in ready:
            future.result()
            futures.remove(future)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for path, groups in groupby(plan.groups, key=lambda group: group[0]):
            with pq.ParquetFile(path) as pf:
                for _, rg, keys in groups:
                    if all(plan.episodes[k].idx in done for k in keys):
                        continue
                    for batch in pf.iter_batches(row_groups=[rg], batch_size=32,
                                                 columns=["id", "frame_idx", "image"], use_threads=False):
                        for row, (key, t) in enumerate(zip(batch.column(0).to_pylist(),
                                                           batch.column(1).to_pylist())):
                            ep = plan.episodes.get(key)
                            if ep is None or ep.idx in done:
                                continue
                            cell = batch.column(2)[row]
                            blob = cell["bytes"].as_py() if pa.types.is_struct(cell.type) and cell.is_valid else cell.as_py()
                            if not isinstance(blob, bytes) or not blob:
                                raise ValueError(f"{key}, frame {t}: expected embedded image bytes")
                            pending.add(ep.idx, t, blob)
                            counts[ep.idx] += 1
                            if counts[ep.idx] == len(ep.state):
                                if len(futures) >= args.workers:
                                    reap()
                                futures.add(pool.submit(write_episode, work, ep, pending.take(ep.idx), args.size))
            print(f"Scanned images in {path.name}", flush=True)
        while futures:
            reap()


def weighted_distribution(values, weights):
    """Exact linearly interpolated percentiles of integer-weighted training samples."""
    total = int(weights.sum())
    stats = {k: [] for k in ("mean", "std", "q01", "q99")}
    for v in values.T:
        v = v.astype(np.float64)
        mean = np.average(v, weights=weights)
        stats["mean"].append(float(mean))
        stats["std"].append(float(np.sqrt(np.average((v - mean)**2, weights=weights))))
        order = np.argsort(v)
        cdf = np.cumsum(weights[order])
        for key, q in (("q01", 0.01), ("q99", 0.99)):
            rank = (total - 1) * q
            indexes = np.searchsorted(cdf, [int(np.floor(rank)), int(np.ceil(rank))], side="right")
            lo, hi = v[order[indexes]]
            stats[key].append(float(lo + (rank % 1) * (hi - lo)))
    return stats


def write_openpi_stats(meta, episodes, horizon):
    # A future step is sampled from up to H starts. Beyond the episode the reader
    # repeats the last action, so add those remaining samples to the terminal frame.
    action_weights = []
    for ep in episodes:
        n = len(ep.action)
        w = np.minimum(np.arange(1, n + 1, dtype=np.int64), horizon)
        w[-1] += n * horizon - w.sum()
        action_weights.append(w)
    weights = np.concatenate(action_weights)
    states = np.concatenate([ep.state for ep in episodes])
    actions = np.concatenate([ep.action for ep in episodes])
    stats = {"state": weighted_distribution(states, np.ones_like(weights)),
             "actions": weighted_distribution(actions, weights)}
    dest = meta / "openpi"
    dest.mkdir(exist_ok=True)
    atomic_lines(dest / "norm_stats.json", [{"norm_stats": stats}])


def publish(plan, work, out, size, horizon):
    meta = work / "meta"
    meta.mkdir(exist_ok=True)
    tasks = list(plan.tasks)
    eps = list(plan.episodes.values())
    atomic_lines(meta / "tasks.jsonl", ({"task_index": i, "task": task} for i, task in enumerate(tasks)))
    atomic_lines(meta / "episodes.jsonl", ({"episode_index": e.idx, "tasks": [tasks[e.task]],
                                            "length": len(e.state)} for e in eps))
    atomic_lines(meta / "source_episodes.jsonl", ({"episode_index": e.idx, "source_id": e.source} for e in eps))

    def stats_rows():
        for ep in eps:
            footer = pq.read_metadata(out_path(work, ep.idx))
            if footer.num_rows != len(ep.state) or footer.metadata[b"uavflow.id"].decode() != ep.source:
                raise ValueError(f"checkpoint mismatch at episode {ep.idx}")
            yield {"episode_index": ep.idx, "stats": json.loads(footer.metadata[b"uavflow.stats"])}

    atomic_lines(meta / "episodes_stats.jsonl", stats_rows())
    features = {IMAGE: {"dtype": "image", "shape": [size, size, 3], "names": ["height", "width", "channels"]},
                STATE: {"dtype": "float32", "shape": [4], "names": ["x_m", "y_m", "z_m", "yaw_deg"]},
                ACTION: {"dtype": "float32", "shape": [4], "names": ["dx_m", "dy_m", "dz_m", "dyaw_rad"]},
                **{k: {"dtype": v, "shape": [1], "names": None} for k, v in SCALARS.items()}}
    info = {"codebase_version": "v2.1", "robot_type": "uavflow", "total_episodes": len(eps),
            "total_frames": plan.frames, "total_tasks": len(tasks), "total_videos": 0,
            "total_chunks": (len(eps) + CHUNK - 1) // CHUNK, "chunks_size": CHUNK, "fps": FPS,
            "splits": {"train": f"0:{len(eps)}"}, "data_path": DATA_PATH, "video_path": None, "features": features}
    atomic_lines(meta / "info.json", [info])
    write_openpi_stats(meta, eps, horizon)
    work.rename(out)
    print(f"Published {out}: {len(eps):,} episodes, {plan.frames:,} frames, {len(tasks):,} tasks.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="directory of train-*-of-*.parquet source shards")
    parser.add_argument("--output", type=Path, required=True, help="destination repo directory, e.g. .../local/uavflow")
    parser.add_argument("--workers", type=int, default=4, help="concurrent CPU episode writers")
    parser.add_argument("--size", type=int, default=224, help="square RGB output resolution")
    parser.add_argument("--limit-episodes", type=int, help="pilot run using the first N complete trajectories")
    parser.add_argument("--action-horizon", type=int, default=10, help="horizon for OpenPI normalization statistics")
    parser.add_argument("--instruction-field", choices=["instruction", "instruction_unified"], default="instruction")
    parser.add_argument("--buffer-mib", type=int, default=256, help="RAM for incomplete compressed frame sets")
    parser.add_argument("--scratch", type=Path, help="parent for temporary spill database (default TMPDIR or /tmp)")
    args = parser.parse_args()
    if min(args.size, args.workers, args.buffer_mib, args.action_horizon) < 1 or (args.limit_episodes is not None and args.limit_episodes < 1):
        parser.error("size, workers, buffer-mib, action-horizon and limit-episodes must be positive")
    files = sorted(args.input.glob("train-*-of-*.parquet"))
    if not files:
        parser.error(f"no train-*-of-*.parquet in {args.input}")
    parts = [re.fullmatch(r"train-(\d+)-of-(\d+)\.parquet", f.name) for f in files]
    if not all(parts):
        parser.error("unexpected shard name")
    total = int(parts[0][2])
    if not all(int(m[2]) == total and int(m[1]) == i for i, m in enumerate(parts)):
        parser.error("expected one consecutive set of source shards starting at 00000")
    if len(files) != total and not args.limit_episodes:
        parser.error(f"found {len(files)} of {total} shards; stage the rest or run a pilot with --limit-episodes")
    out = args.output.resolve()
    work = out.with_name(out.name + ".inprogress")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Lock outside the directory that will be renamed. Lock is released by the OS on exit.
    with out.with_name("." + out.name + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error(f"another process is converting to {out}")
        manifest = {"writer": 3, "horizon": args.action_horizon, "size": args.size, "instruction_field": args.instruction_field,
                    "limit": args.limit_episodes, "files": [[f.name, f.stat().st_size, f.stat().st_mtime_ns] for f in files]}
        if out.exists():
            if (out / "meta/info.json").is_file() and (out / "conversion.json").is_file() and json.loads((out / "conversion.json").read_text()) == manifest:
                print(f"Already complete: {out}")
                return
            parser.error(f"destination already exists with different contents: {out}")
        work.mkdir(exist_ok=True)
        manifest_path = work / "conversion.json"
        if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
            parser.error(f"different inputs or conversion options in {work}; choose another output")
        atomic_lines(manifest_path, [manifest])
        plan = index_shards(files, args)
        if args.limit_episodes and len(plan.episodes) != args.limit_episodes:
            parser.error(f"only found {len(plan.episodes)} of {args.limit_episodes} requested trajectories")
        with tempfile.TemporaryDirectory(dir=args.scratch, prefix="uavflow-") as tmp:
            with closing(sqlite3.connect(Path(tmp) / "frames.db")) as db:
                write_data(plan, work, args, PendingFrames(db, args.buffer_mib * 1024**2))
        publish(plan, work, out, args.size, args.action_horizon)


if __name__ == "__main__":
    main()
