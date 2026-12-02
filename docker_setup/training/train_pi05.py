"""JAX full/LoRA launcher for a registered, dataset-specific OpenPI config."""
import argparse
import dataclasses
import sys
sys.path.insert(0, "/opt/openpi")
from openpi.training import config as configs
from openpi.training import weight_loaders
from scripts import train

parser = argparse.ArgumentParser()
parser.add_argument("--config", required=True, help="Registered OpenPI dataset config; must use pi05")
parser.add_argument("--mode", choices=["full", "lora"], required=True)
parser.add_argument("--exp-name", required=True)
parser.add_argument("--batch-size", type=int, default=8)
parser.add_argument("--fsdp-devices", type=int, default=1)
parser.add_argument("--steps", type=int, default=30000)
parser.add_argument("--initial-params", help="JAX params directory, e.g. Stage-1 checkpoint/<step>/params")
parser.add_argument("--resume", action="store_true")
a = parser.parse_args()
cfg = configs.get_config(a.config)
if not getattr(cfg.model, "pi05", False):
    parser.error("Choose a pi05=True config; pi0 is a different model.")
model = dataclasses.replace(cfg.model, paligemma_variant="gemma_2b_lora" if a.mode == "lora" else "gemma_2b",
                            action_expert_variant="gemma_300m_lora" if a.mode == "lora" else "gemma_300m")
updates = dict(model=model, exp_name=a.exp_name,
               batch_size=a.batch_size, fsdp_devices=a.fsdp_devices, num_train_steps=a.steps,
               checkpoint_base_dir="/workspace/checkpoints", resume=a.resume, overwrite=False,
               freeze_filter=model.get_freeze_filter(), ema_decay=None if a.mode == "lora" else cfg.ema_decay,
               wandb_enabled=False)
if a.initial_params:
    updates["weight_loader"] = weight_loaders.CheckpointWeightLoader(a.initial_params)
train.main(dataclasses.replace(cfg, **updates))
