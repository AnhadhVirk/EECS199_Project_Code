import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image
from lerobot.common.datasets.lerobot_dataset import LeRobotDataset

from dataset_download.convert_uavflow_lerobot import EpisodeProgress, convert, episode_arrays, parquet_rows


def make_rows(episode_id):
    log = {
        "raw_logs": [
            [100, 200, 1, 0, 90, 0, 1000],
            [100, 201, 2, 0, 179, 0, 1000.2],
            [99, 201, 2, 0, -179, 0, 1000.4],
        ],
        "preprocessed_logs": [
            [0, 0, 0, 0, 0],
            [1, 0, 1, 0, 89],
            [1, 1, 1, 0, 91],
        ],
        "instruction": "Fly forward",
    }
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), color=(200, 30, 50)).save(buffer, format="PNG")
    return [
        {"id": episode_id, "frame_idx": i, "log": json.dumps(log),
         "image": {"bytes": buffer.getvalue(), "path": None}}
        for i in range(3)
    ]


class ConvertTests(unittest.TestCase):
    def test_upstream_local_actions_and_wrap(self):
        state, action = episode_arrays(json.loads(make_rows("a")[0]["log"]))
        np.testing.assert_allclose(state[1], [1, 0, 1, 89])
        np.testing.assert_allclose(action[0], [1, 0, 1, np.deg2rad(89)], atol=1e-6)
        np.testing.assert_allclose(action[1, 3], np.deg2rad(2), atol=1e-6)
        np.testing.assert_array_equal(action[-1], np.zeros(4))

    def test_interleaved_episodes_roundtrip_lerobot(self):
        a, b = make_rows("a"), make_rows("b")
        rows = [a[2], b[0], a[0], b[2], a[1], b[1]]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dataset"
            convert(iter(rows), output, "test/uav", partial_source=True)
            dataset = LeRobotDataset("test/uav", root=output)
            self.assertEqual(dataset.num_episodes, 2)
            self.assertEqual(dataset.num_frames, 6)
            self.assertEqual(dataset[0]["observation.images.front"].shape, (3, 16, 16))
            np.testing.assert_allclose(
                dataset[0]["observation.images.front"][:, 0, 0].numpy(),
                np.array([200, 30, 50]) / 255, atol=1e-6,
            )
            np.testing.assert_allclose(dataset[0]["action"].numpy(), [1, 0, 1, np.deg2rad(89)], atol=1e-6)
            manifest = json.loads((output / "conversion_manifest.json").read_text())
            self.assertEqual(manifest["episode_ids"], ["a", "b"])
            self.assertTrue(manifest["partial"])

    def test_incomplete_episode_does_not_create_success_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dataset"
            with self.assertRaisesRegex(ValueError, "Incomplete episodes"):
                convert(iter(make_rows("a")[:1]), output, "test/uav")
            self.assertFalse((output / "conversion_manifest.json").exists())

    def test_duplicate_and_invalid_timestamps_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = make_rows("a")
            with self.assertRaisesRegex(ValueError, "duplicate frame"):
                convert(iter([rows[0], rows[0]]), Path(tmp) / "dataset", "test/uav")
        log = json.loads(make_rows("a")[0]["log"])
        log["raw_logs"][1][-1] = log["raw_logs"][0][-1]
        with self.assertRaisesRegex(ValueError, "timestamps"):
            episode_arrays(log)

    def test_irregular_episode_is_skipped_and_reported(self):
        irregular = make_rows("irregular")
        log = json.loads(irregular[0]["log"])
        log["raw_logs"][1][-1] += 0.15
        log["raw_logs"][2][-1] += 0.15
        for row in irregular:
            row["log"] = json.dumps(log)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dataset"
            convert(iter(irregular + make_rows("valid")), output, "test/uav")
            manifest = json.loads((output / "conversion_manifest.json").read_text())
            self.assertEqual(manifest["episode_ids"], ["valid"])
            self.assertIn("irregular", manifest["skipped_irregular_timing"])
            self.assertEqual(LeRobotDataset("test/uav", root=output).num_episodes, 1)

    def test_command_line_converts_parquet_and_refuses_partial_upload(self):
        script = Path(__file__).with_name("convert_uavflow_lerobot.py")
        with tempfile.TemporaryDirectory() as tmp:
            parquet = Path(tmp) / "source.parquet"
            output = Path(tmp) / "dataset"
            pq.write_table(pa.Table.from_pylist(make_rows("local")), parquet)
            command = [sys.executable, str(script), "--output", str(output),
                       "--repo-id", "test/uav", "--parquet", str(parquet)]
            subprocess.run(command, check=True, capture_output=True, text=True)
            dataset = LeRobotDataset("test/uav", root=output)
            self.assertEqual(dataset.num_frames, 3)
            result = subprocess.run(command + ["--push"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--allow-partial-upload", result.stderr)

    def test_progress_estimates_then_counts_unique_episodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "one.parquet", Path(tmp) / "two.parquet"]
            pq.write_table(pa.Table.from_pylist(make_rows("a") + make_rows("b")), paths[0])
            pq.write_table(pa.Table.from_pylist(make_rows("b") + make_rows("c")), paths[1])
            progress = EpisodeProgress(total_shards=2)
            rows = parquet_rows(paths, progress)
            next(rows)
            progress.converted = 1
            output = io.StringIO()
            with redirect_stdout(output):
                progress.report()
            self.assertIn("1/4 (estimated); 3 left", output.getvalue())
            list(rows)
            output = io.StringIO()
            with redirect_stdout(output):
                progress.report()
            self.assertIn("1/3 (actual); 2 left", output.getvalue())


if __name__ == "__main__":
    unittest.main()
