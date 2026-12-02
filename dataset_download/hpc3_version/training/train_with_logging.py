"""Train the full JAX pi0.5 model with the pinned v2-train runtime and automatic logging."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import datetime
import runpy
import sys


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


class MetricsLogger:
    """Log training metrics to JSON file."""
    
    def __init__(self, log_file: Path):
        self.log_file = log_file
        self.metrics = []
        self.start_time = datetime.datetime.now()
        
    def log(self, step: int, loss: float = None, lr: float = None, **kwargs):
        """Log a training step."""
        entry = {
            "step": step,
            "timestamp": datetime.datetime.now().isoformat(),
            "elapsed_seconds": (datetime.datetime.now() - self.start_time).total_seconds(),
        }
        
        if loss is not None:
            entry["loss"] = float(loss)
        if lr is not None:
            entry["learning_rate"] = float(lr)
        
        entry.update(kwargs)
        self.metrics.append(entry)
        
        # Save every entry
        self.save()
    
    def save(self):
        """Save metrics to file."""
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            self.log_file.write_text(json.dumps(self.metrics, indent=2))
        except Exception as e:
            print(f"Warning: Failed to save metrics: {e}", file=sys.stderr)


def main():
    import jax
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default="local/uavflow")
    p.add_argument("--experiment", default="uavflow-full")
    p.add_argument("--steps", type=int, default=30000)
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--save-every", type=int, default=250)
    p.add_argument("--enable-wandb", action="store_true", help="Enable Weights & Biases logging")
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
        
        # Initialize metrics logger
        metrics_logger = MetricsLogger(state / "training_metrics.json")
        
        # Log training configuration
        config_entry = {
            "step": 0,
            "type": "config",
            "config": {
                "experiment": a.experiment,
                "repo": a.repo,
                "total_steps": a.steps,
                "batch_size": a.batch,
                "save_every": a.save_every,
                "total_frames_in_dataset": info["total_frames"],
                "horizon": horizon,
                "gpus": jax.device_count(),
                "num_workers": 4,
                "wandb_enabled": a.enable_wandb,
            }
        }
        metrics_logger.metrics.append(config_entry)
        metrics_logger.save()
        
        # Print configuration
        print("=" * 70)
        print("Training Configuration")
        print("=" * 70)
        print(f"Experiment:     {a.experiment}")
        print(f"Repository:     {a.repo}")
        print(f"Steps:          {a.steps:,}")
        print(f"Batch size:     {a.batch}")
        print(f"Save interval:  Every {a.save_every} steps")
        print(f"GPUs:           {jax.device_count()}")
        print(f"Dataset frames: {info['total_frames']:,}")
        print(f"Logging:        {state / 'training_metrics.json'}")
        print("=" * 70)
        print()
        
        # Create training configuration
        cfg = config(a.repo, horizon, exp_name=a.experiment, batch_size=a.batch, 
                     num_train_steps=a.steps, num_workers=4, fsdp_devices=jax.device_count(),
                     save_interval=a.save_every, keep_period=None,
                     checkpoint_base_dir="/work/training/checkpoints", resume=True, 
                     wandb_enabled=a.enable_wandb)
        
        # Run training
        try:
            result = runpy.run_path("/opt/openpi/scripts/train.py")["main"](cfg)
        except Exception as e:
            # Log training failure
            error_entry = {
                "step": -1,
                "type": "error",
                "error": str(e),
                "timestamp": datetime.datetime.now().isoformat(),
            }
            metrics_logger.metrics.append(error_entry)
            metrics_logger.save()
            raise
        
        # Verify final checkpoint
        final = cfg.checkpoint_dir / str(a.steps-1)
        if not (final/"params").is_dir() or not (final/"assets/openpi/norm_stats.json").is_file():
            raise RuntimeError(f"Final checkpoint incomplete: {final}")
        
        # Log training completion
        completion_entry = {
            "step": a.steps,
            "type": "completion",
            "final_checkpoint": str(final),
            "timestamp": datetime.datetime.now().isoformat(),
            "status": "success",
        }
        metrics_logger.metrics.append(completion_entry)
        metrics_logger.save()
        
        # Print summary
        print()
        print("=" * 70)
        print("Training Complete ✅")
        print("=" * 70)
        print(f"Final checkpoint:  {final}")
        print(f"Metrics file:      {state / 'training_metrics.json'}")
        print(f"Configuration:     {state / 'run_config.json'}")
        print("=" * 70)
        print()
        
        # Create summary file
        summary = {
            "experiment": a.experiment,
            "status": "complete",
            "total_steps": a.steps,
            "batch_size": a.batch,
            "total_frames_seen": a.batch * a.steps,
            "checkpoint_directory": str(cfg.checkpoint_dir),
            "final_checkpoint": str(final),
            "metrics_file": str(state / "training_metrics.json"),
            "config_file": str(state / "run_config.json"),
            "completion_time": datetime.datetime.now().isoformat(),
        }
        (state / "summary.json").write_text(json.dumps(summary, indent=2))
        print(f"Summary saved to: {state / 'summary.json'}")
        
        (state/"complete").touch()


if __name__=="__main__":
    main()
