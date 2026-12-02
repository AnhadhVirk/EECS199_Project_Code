"""Train the full JAX pi0.5 model with the pinned v2-train runtime."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy


def config(repo, horizon, **kwargs):
    from openpi.training import config as c
    from openpi.models.pi0_config import Pi0Config
    from openpi.training.weight_loaders import CheckpointWeightLoader
    from uavflow_policy import data_transforms
    meta = Path(os.environ.get("HF_LEROBOT_HOME", ".")) / repo / "meta"
    return c.TrainConfig(name="pi05_uavflow",
        model=Pi0Config(pi05=True, discrete_state_input=True, action_horizon=horizon),
        data=c.SimpleDataConfig(repo_id=repo, assets=c.AssetsConfig(assets_dir=str(meta), asset_id="openpi"),
            base_config=c.DataConfig(action_sequence_keys=("action",), prompt_from_task=True),
            data_transforms=data_transforms),
        weight_loader=CheckpointWeightLoader("gs://openpi-assets/checkpoints/pi05_base/params"), **kwargs)


def main():
    import jax
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default="local/uavflow")
    p.add_argument("--experiment", default="uavflow-full")
    p.add_argument("--steps", type=int, default=30000)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--save-every", type=int, default=250)
    a = p.parse_args()
    if Path(a.experiment).name != a.experiment or a.experiment in ("", ".", ".."):
        p.error("invalid experiment name")
    if min(a.steps,a.batch,a.save_every)<1 or a.batch % jax.device_count():
        p.error("positive counts and a batch divisible by GPU count are required")
    if any(d.platform != "gpu" for d in jax.devices()):
        p.error("JAX did not find the allocated GPU")
    root = Path(os.environ["HF_LEROBOT_HOME"]) / a.repo
    info = json.loads((root/"meta/info.json").read_text())
    manifest = (root/"conversion.json").read_bytes()
    norm = (root/"meta/openpi/norm_stats.json").read_bytes()
    horizon = json.loads(manifest)["horizon"]
    if info["codebase_version"]!="v2.1" or info["fps"]!=5 or info["total_frames"]<a.batch:
        p.error("expected a converted 5 Hz LeRobot v2.1 dataset with at least one batch")
    state = Path("/work/training/runs") / a.experiment
    state.mkdir(exist_ok=True,parents=True)
    with (state/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spec = dict(experiment=a.experiment,repo=a.repo,horizon=horizon,steps=a.steps,batch=a.batch,
                    frames=info["total_frames"],source_hash=hashlib.sha256(manifest+norm).hexdigest())
        path = state/"run_config.json"
        if path.exists() and json.loads(path.read_text())!=spec:
            p.error("changed training settings; select another experiment name")
        path.with_suffix(".tmp").write_text(json.dumps(spec,indent=2))
        path.with_suffix(".tmp").replace(path)
        if (state/"complete").exists():
            print("Training already complete")
            return
        cfg = config(a.repo,horizon,exp_name=a.experiment,batch_size=a.batch,num_train_steps=a.steps,
                     num_workers=4,fsdp_devices=jax.device_count(),save_interval=a.save_every,keep_period=None,
                     checkpoint_base_dir="/work/training/checkpoints",resume=True,wandb_enabled=False)
        runpy.run_path("/opt/openpi/scripts/train.py")["main"](cfg)
        final = cfg.checkpoint_dir / str(a.steps-1)
        if not (final/"params").is_dir() or not (final/"assets/openpi/norm_stats.json").is_file():
            raise RuntimeError(f"Final checkpoint incomplete: {final}")
        (state/"complete").touch()


if __name__=="__main__":
    main()
