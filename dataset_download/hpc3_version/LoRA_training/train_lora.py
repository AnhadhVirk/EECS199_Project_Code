import argparse
import json
import os
import runpy
from pathlib import Path
import jax
from openpi.training import config as c, weight_loaders
from openpi.models.pi0_config import Pi0Config
from clover_policy import data_transforms

def make_config(parent,horizon,experiment,steps,batch,save_every=250):
    model=Pi0Config(pi05=True,discrete_state_input=True,action_horizon=horizon,
                    paligemma_variant='gemma_2b_lora',action_expert_variant='gemma_300m_lora')
    return c.TrainConfig(name='pi05_clover_lora',exp_name=experiment,model=model,
        data=c.SimpleDataConfig(repo_id='local/clover_train',
            assets=c.AssetsConfig(assets_dir=str(parent/'assets'),asset_id='openpi'),
            base_config=c.DataConfig(action_sequence_keys=('action',),prompt_from_task=True),
            data_transforms=data_transforms),
        weight_loader=weight_loaders.CheckpointWeightLoader(str(parent/'params')),
        freeze_filter=model.get_freeze_filter(),ema_decay=None,
        batch_size=batch,num_train_steps=steps,num_workers=2,fsdp_devices=jax.device_count(),
        checkpoint_base_dir='/work/training/checkpoints',save_interval=save_every,
        keep_period=None,resume=True,wandb_enabled=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--parent',default='uavflow-full')
    p.add_argument('--experiment',default='clover-lora')
    p.add_argument('--steps',type=int,default=500)
    p.add_argument('--batch',type=int,default=4)
    p.add_argument('--save-every',type=int,default=250)
    a=p.parse_args()
    runs=Path('/work/training/runs')/a.parent
    if not (runs/'complete').is_file(): p.error('Parent full fine-tune has no completion marker')
    spec=json.loads((runs/'run_config.json').read_text())
    parent=Path('/work/training/checkpoints/pi05_uavflow')/a.parent/str(spec['steps']-1)
    if not (parent/'params').is_dir() or not (parent/'assets/openpi/norm_stats.json').is_file():
        p.error(f'Missing complete parent inference checkpoint at {parent}')
    if min(a.steps,a.batch,a.save_every)<1 or a.batch%jax.device_count() or jax.default_backend()!='gpu':
        p.error('Use a GPU allocation and a positive global batch divisible by GPU count')
    root=Path(os.environ['HF_LEROBOT_HOME'])/'local/clover_train'
    if json.loads((root/'meta/info.json').read_text())['total_frames']<a.batch:
        p.error('Clover train split has fewer frames than the batch size')
    cfg=make_config(parent,spec['horizon'],a.experiment,a.steps,a.batch,a.save_every)
    import hashlib
    from fcntl import flock,LOCK_EX,LOCK_NB
    state=Path('/work/training/runs/pi05_clover_lora')/a.experiment
    state.mkdir(parents=True,exist_ok=True)
    with (state/'lock').open('a') as f:
        flock(f,LOCK_EX|LOCK_NB)
        signature=dict(parent=str(parent),horizon=spec['horizon'],steps=a.steps,batch=a.batch,
            manifest=hashlib.sha256((root/'conversion.json').read_bytes()).hexdigest())
        record=state/'run_config.json'
        if record.exists() and json.loads(record.read_text())!=signature:
            p.error('Use a new experiment name for a changed dataset, parent or schedule')
        record.write_text(json.dumps(signature,indent=2))
        if (state/'complete').exists(): return
        runpy.run_path('/opt/openpi/scripts/train.py')['main'](cfg)
        if not (cfg.checkpoint_dir/str(a.steps-1)/'params').is_dir(): raise RuntimeError('Missing final parameters')
        (state/'complete').touch()
if __name__=='__main__': main()
