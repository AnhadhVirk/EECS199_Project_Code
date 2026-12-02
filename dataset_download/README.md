# Dataset download and conversion

## UAV-Flow to LeRobot for OpenPI

`convert_uavflow_lerobot.py` writes a real LeRobot **v2.1** dataset using
the LeRobot version pinned by this project's OpenPI training image
(OpenPI `215abfb217dbac7d5f1273282331b9b1866c0479`). It is not LeRobot v3.
Use that image's Python environment, which includes LeRobot, NumPy, Pillow,
PyArrow and huggingface-hub. The dataset source is pinned to
[`wangxiangyu0814/UAV-Flow`](https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow)
revision `262d4cfa1ae05d578204583414c085c88ef2cfe7`.

From the project root:

```bash
# Inspect options
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py --help

# Smoke test: downloads the first source shard, then converts one episode.
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-smoke --max-episodes 1

# Full conversion; output must not already exist.
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-lerobot
```

By default the target ID is `anhadhv/uavflow_lerobot`. Override with
`--repo-id USER/DATASET`. The converter downloads one entire source parquet
shard at a time to the system temporary directory (set `TMPDIR` to a
filesystem with enough free space), spools pending frames next to the output,
and removes its temporary files. The source is approximately 260 GB across 54
shards; individual shards are about 5 GB. Plan for the complete output and
temporary space as well. Conversion is not resumable: if interrupted or it
fails, inspect the incomplete output and select a fresh output directory.
The episode progress bar estimates the total from indexed shards; it becomes
exact once all shards have been indexed. Skipped episodes count as processed.
With `--max-episodes`, the bar instead tracks the requested conversion target.
The writer uses four image-writing threads and preserves source image bytes
until writing each LeRobot episode.

For downloaded source files, add `--parquet /path/shard1.parquet
/path/shard2.parquet`. This treats the result as partial even if all shards
are supplied. Episodes may span shards; missing, duplicate or invalid frames
and non-monotonic timestamps fail conversion. Episodes with positive frame
intervals more than 0.12 seconds away from 0.2 seconds are skipped and listed
in `conversion_manifest.json`; their images and labels are not included.

### Publish

The converter does **not** upload unless explicitly requested. Log in
separately with a Hugging Face token that has write access (do not put tokens
in commands or source files):

```bash
/opt/openpi/.venv/bin/huggingface-cli login
/opt/openpi/.venv/bin/python dataset_download/convert_uavflow_lerobot.py \
  --output /workspace/uavflow-lerobot --publish-only
```

Alternatively add `--push` to a conversion command. A new repository is
public by default; `--private` requests a private new repository. Existing
repository visibility is not changed. Partial conversions require the explicit
`--allow-partial-upload` flag. The conversion manifest and dataset card are
included in the upload. Check the target repository and its visibility before
publishing, especially if it already exists.

The upstream project declares its dataset content
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/); this is a
noncommercial license. Preserve attribution, modification notice and any
applicable third-party notices when redistributing. See the upstream
[licensing scope](https://github.com/buaa-colalab/UAV-Flow/blob/db77227379f07ff50eb111130b89063945459804/LICENSING.md).

### Data semantics and training boundary

Each frame has `observation.images.front` (RGB), `observation.state` (four
values from `preprocessed_logs` columns 0, 1, 2, 4), `action` (four floats)
and a LeRobot task string (`instruction_unified`, falling back to
`instruction`). State is position in the first-frame coordinate system and yaw
in degrees, following the [upstream loader](https://github.com/buaa-colalab/UAV-Flow/blob/db77227379f07ff50eb111130b89063945459804/flowVLA/starVLA/dataloader/uav_datasets.py).
The action is `[local_dx, local_dy, local_dz, delta_yaw_rad]`, derived from
successive raw poses by rotating displacement by negative current yaw and
wrapping the yaw difference. The last action is zero, matching upstream.
These are observed pose changes, **not** recorded flight-controller commands.
Check the source and deployment coordinate conventions and action scaling
before using this on a drone. Image timestamps in LeRobot are uniform at the
nominal 5 Hz; the source timestamps are validated but not preserved.

This dataset alone does not register an OpenPI config or start training.
Create a dataset-specific OpenPI pi0.5 config and transforms mapping the
single front camera, four-value state, four-value action, and task prompt;
ensure inference uses the same representation. Split episodes before
computing normalization statistics to avoid evaluation leakage. Then follow the
[training instructions](../docker_setup/README.md#pi05-full-and-lora-fine-tuning)
to compute training-only statistics and launch full fine-tuning. Validate a
training batch and held-out trajectories before deployment. No training has
been performed by this converter.

## Existing importer API

`DatasetImporter` downloads UAV-Flow parquet files or the Indoor UAV
`vla_ins.zip` at pinned revisions; Clover4 downloading is not implemented.
`streamDataset(parquetFiles=None)` streams UAV-Flow rows from the Hub or local
parquet. `convertToLeRobot(...)` is a legacy custom JSON/PNG episode writer,
**not** a LeRobot dataset, and has known correctness issues. Do not use it as
input to OpenPI. `examples.py` demonstrates this legacy API.

## Tests

```bash
/opt/openpi/.venv/bin/python -m unittest dataset_download.test_convert_uavflow_lerobot -v
```
