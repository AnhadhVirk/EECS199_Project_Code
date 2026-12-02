# Convert real-world UAV-Flow for OpenPI π0.5 on UCI HPC3

This kit turns the published camera frames and flight logs into a LeRobot **v2.1** dataset for the OpenPI JAX trainer in the Clover `v2-train` kit. Conversion runs on CPUs. The download is public. The full release has 54 source shards, about 258 GB in decimal units, plus space needed for the output. Put both on a lab filesystem or your allocated `/pub` space. The first training read also builds a Hugging Face Arrow cache on the training machine.

## 1. Set up the environment

Extract the ZIP on HPC3, enter its directory, and request an interactive compute node for setup. Submit the batch jobs below from the directory that contains `convert_uavflow.py`.

```bash
unzip UAVFlow_OpenPI_HPC3.zip
cd UAVFlow_OpenPI_HPC3
srun -p free -c 2 --mem=8G --time=02:00:00 --pty /bin/bash -i
```

On the allocated node, run the following. Substitute your lab's shared path for `/pub/$USER` if needed. If a different Miniconda module is available, use it here and export `UAVFLOW_CONDA_MODULE` before submitting jobs.

```bash
export BASE="/pub/$USER/uavflow"
export UAVFLOW_ENV="/pub/$USER/envs/uavflow-convert"
export UAVFLOW_CONDA_MODULE=miniconda3/23.5.2
mkdir -p "$BASE/raw" "$BASE/hf-cache" "$(dirname "$UAVFLOW_ENV")"
module load "$UAVFLOW_CONDA_MODULE"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda env create -p "$UAVFLOW_ENV" -f environment.yml
conda activate "$UAVFLOW_ENV"
export HF_HOME="$BASE/hf-cache"
```

[RCIC Conda and Slurm instructions](https://rcic.uci.edu/software/user-installed.html)

## 2. Stage the data and submit a pilot

If the published Parquet shards are already on HPC3, point `--input` at their directory and skip the download. The files must have their original `train-00000-of-00054.parquet` naming. For a pilot, download only the first shard (about 4.94 GB).

```bash
python - <<'PY'
from huggingface_hub import snapshot_download
import os

snapshot_download(
    "wangxiangyu0814/UAV-Flow", repo_type="dataset",
    revision="262d4cfa1ae05d578204583414c085c88ef2cfe7",
    local_dir=os.path.join(os.environ["BASE"], "raw"),
    allow_patterns="train-00000-of-00054.parquet",
)
PY

sbatch convert.sbatch --input "$BASE/raw" \
  --output "$BASE/lerobot/local/uavflow-pilot" --limit-episodes 10
```

Slurm prints a job ID. Use `squeue -u "$USER"` and `tail -f uavflow-JOBID.log`. The last line of a successful conversion gives the final directory and the counts. Inspect `meta/info.json` for its frame count and `du -sh "$BASE/lerobot/local/uavflow-pilot"` for size. Scale the pilot's bytes per frame by the full dataset's roughly 1.79 million frames for a preliminary output-space estimate. Episode lengths and JPEG sizes vary.

## 3. Convert all 54 shards

On a compute node with the conversion environment active and the same `BASE` and `HF_HOME` set, stage the remaining files. This reuses the first shard. For a long download, use a batch allocation or reconnect to a persistent shell.

```bash
python - <<'PY'
from huggingface_hub import snapshot_download
import os

snapshot_download(
    "wangxiangyu0814/UAV-Flow", repo_type="dataset",
    revision="262d4cfa1ae05d578204583414c085c88ef2cfe7",
    local_dir=os.path.join(os.environ["BASE"], "raw"),
    allow_patterns="train-*-of-*.parquet", max_workers=3,
)
PY

sbatch convert.sbatch --input "$BASE/raw" --output "$BASE/lerobot/local/uavflow"
```

The provided job requests 8 CPUs, 24 GB of RAM and 24 hours on `standard`. One core feeds seven concurrent episode writers. Set `--account=YOUR_SLURM_ACCOUNT` before the script name if your allocation requires it. To change resources, for example, use `sbatch --cpus-per-task=4 --mem=12G convert.sbatch ...`. If you return to the login node, set `BASE` there too and export `UAVFLOW_ENV` or `UAVFLOW_CONDA_MODULE` if you changed the defaults.

**Restart after a time limit.** Submit the same command with the same sources and options. A sibling `.inprogress` directory holds atomically written episodes. The converter reindexes the small projected columns, skips completed episode files, and reads image row groups only where work remains. On completion it publishes the directory with one rename. Use a fresh output name for a different source snapshot, pilot, image size, instruction field or normalization horizon. Keep staged input files in place during a run. For a pilot that uses only the first shard, rerun against the same shard list to reuse its checkpoints.

## 4. What the converter writes

| LeRobot field | Meaning |
| --- | --- |
| `observation.images.front` | Single onboard RGB frame. Default 224 × 224, aspect ratio preserved with centered black padding when needed. |
| `observation.state` | Four float32 values from `preprocessed_logs` columns 0, 1, 2 and 4. Position is in metres relative to the first pose, and relative yaw is in degrees. |
| `action` | Four float32 values. Next-frame translation in metres in the **current yaw-aligned local frame**, followed by wrapped yaw change in radians. The terminal action is zero. |
| `task_index` | Lookup into `meta/tasks.jsonl` for the original instruction. Pass `--instruction-field instruction_unified` to use the canonical phrasing. |
| `timestamp` | Seconds from the start of the trajectory on the published 5 Hz sample grid, computed as `frame_index / 5`. |
| `episode_index`, `frame_index`, `index` | Consecutive episode ID, zero-based frame number in the episode, and consecutive global row number. |

Source trajectories are keyed by `id` across shard boundaries, and ordered per trajectory by `frame_idx`. Duplicate, missing, and out-of-range frames cause an error. Projection during indexing avoids reading the image column. Each trajectory's repeated log is parsed once. Image processing then streams through the necessary shards in batches. Compressed images belonging to incomplete trajectories spill to `$TMPDIR` or `/tmp` if their combined buffer exceeds 256 MiB. Override with `--buffer-mib` or `--scratch /path/to/existing/node-local-directory`. JPEGs already matching the requested size and RGB mode keep their original bytes. Model-ready frames are stored inside per-episode Parquet files, so there is no loose-JPEG staging tree or MP4 encode.

The source-to-output mapping is in `meta/source_episodes.jsonl`. The published train split is preserved in full. If you define a separate evaluation set, hold out whole trajectories and compute training normalization on the retained episodes.

[Published data](https://huggingface.co/datasets/wangxiangyu0814/UAV-Flow) · [UAV-Flow reference state/action calculation](https://github.com/buaa-colalab/UAV-Flow/blob/main/OpenVLA-UAV/prismatic/vla/datasets/uav_dataset.py) · [UAV-Flow paper and sampling rate](https://prince687028.github.io/UAV-Flow/)

## 5. Use the result in v2-train

Copy the **completed** `local/uavflow` directory to your training machine. For example, if the dataset sits at `/workspace/lerobot/local/uavflow`, run the following as the trainer user, with the kit available in the current directory. The pilot can be checked by substituting `local/uavflow-pilot`. The Hugging Face cache path must be writable and have room for the Arrow cache.

```bash
export HF_LEROBOT_HOME=/workspace/lerobot
export HF_DATASETS_CACHE=/workspace/hf-datasets-cache
/opt/openpi/.venv/bin/python uavflow_policy.py local/uavflow
```

The check uses the actual LeRobot reader, looks up a prompt, and loads a ten-step action window. Expect an RGB image of shape `(224, 224, 3)` and actions of shape `(10, 4)`. The reader constructs windows when it samples training frames. The conversion stores each action once.

**Register the full-fine-tuning config.** Copy `uavflow_policy.py` into `/opt/openpi/src/openpi/policies/` in your writable OpenPI checkout. In `src/openpi/training/config.py`, add `from openpi.policies import uavflow_policy` with the imports and add this entry inside the existing `_CONFIGS` list.

```python
TrainConfig(
    name="pi05_uavflow",
    model=pi0_config.Pi0Config(pi05=True, action_horizon=10, discrete_state_input=True),
    data=SimpleDataConfig(
        repo_id="local/uavflow",
        base_config=DataConfig(action_sequence_keys=("action",), prompt_from_task=True),
        data_transforms=uavflow_policy.data_transforms,
    ),
    weight_loader=weight_loaders.CheckpointWeightLoader(
        "gs://openpi-assets/checkpoints/pi05_base/params"
    ),
),
```

This configuration loads the π0.5 base parameters with all parameters trainable, and uses the front image for `base_0_rgb`. Both absent wrist views are masked. The adapter maps `action` to `actions`; the standard model transforms pad four physical dimensions to the model width. The stored actions already represent deltas. Use the matching state convention (including yaw in degrees) when supplying policy inputs.

**Install the generated normalization assets and start training.** The converter computes state and action means, standard deviations, and exact empirical 1st/99th percentiles from the pose arrays. Action statistics account for overlapping training windows and the repeated final action in padded windows. The default horizon is 10 actions, or two seconds of motion at 5 Hz. This avoids a second image pass for normalization.

```bash
cd /opt/openpi
mkdir -p assets/pi05_uavflow/local/uavflow
cp "$HF_LEROBOT_HOME/local/uavflow/meta/openpi/norm_stats.json" \
   assets/pi05_uavflow/local/uavflow/norm_stats.json
.venv/bin/python scripts/train.py pi05_uavflow --exp-name=uavflow-full
```

Choose batch size and sharding for the training GPUs in your allocation. If you change the horizon in the config, set `--action-horizon` to match during conversion. If you change action or state transforms after conversion, regenerate the assets using `.venv/bin/python scripts/compute_norm_stats.py --config-name pi05_uavflow`. The stock script estimates percentiles with histograms, so its numbers can differ slightly from the exact percentiles. Copy training assets from the full training dataset for the full run.

[Target OpenPI revision](https://github.com/Physical-Intelligence/openpi/tree/215abfb217dbac7d5f1273282331b9b1866c0479) · [Pinned LeRobot reader](https://github.com/huggingface/lerobot/blob/0cf864870cf29f4738d3ade893e6fd13fbd7cdb5/lerobot/common/datasets/lerobot_dataset.py)
