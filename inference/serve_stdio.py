"""One GPU, one SSH stream, one loaded policy. Standard output carries only replies."""
import os
import sys
wire = os.fdopen(os.dup(1), 'w', buffering=1)
os.dup2(2,1)
import argparse
import base64
import io
import json
import time
from pathlib import Path
import numpy as np
from PIL import Image
import jax
from openpi.policies.policy_config import create_trained_policy

def emit(obj):
    print(json.dumps(obj,allow_nan=False),file=wire,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--kind',choices=['full','lora'],default='lora')
    p.add_argument('--experiment',default='clover-lora')
    a=p.parse_args()
    root=Path('/work/training')
    lora=a.kind=='lora'
    family='pi05_clover_lora' if lora else 'pi05_uavflow'
    runs=(root/'runs'/family if lora else root/'runs')/a.experiment
    spec=json.loads((runs/'run_config.json').read_text())
    ck=root/'checkpoints'/family/a.experiment/str(spec['steps']-1)
    if not (runs/'complete').exists() or not (ck/'params').is_dir(): raise ValueError('Final checkpoint incomplete: '+str(ck))
    if jax.default_backend()!='gpu': raise RuntimeError('JAX requires a GPU allocation with --nv')
    h=spec['horizon']
    if lora:
        from train_lora import make_config
        cfg=make_config(ck,h,a.experiment,spec['steps'],spec['batch'])
        contract_path=Path('/work/lerobot/local/clover_train/conversion.json')
        import hashlib
        contract=contract_path.read_bytes()
        if hashlib.sha256(contract).hexdigest()!=spec['manifest']: raise ValueError('Dataset conversion manifest differs from training')
        lateral=json.loads(contract)['lateral']
    else:
        from train import config
        cfg=config(spec['repo'],h)
        lateral=None
    policy=create_trained_policy(cfg,str(ck))
    views=['front','down'] if lora else ['front']
    def predict(state,images,prompt):
        obs={'observation.state':state,'prompt':prompt}
        for k,img in zip(views,images): obs['observation.images.'+k]=img
        result=np.asarray(policy.infer(obs)['actions'])
        if result.shape!=(h,4) or not np.isfinite(result).all(): raise ValueError('Invalid action chunk')
        return result
    zeros=np.zeros((224,224,3),np.uint8)
    predict(np.zeros(4,np.float32),[zeros]*len(views),'Hover in place')
    emit({'ready':True,'views':views,'horizon':h,'lateral':lateral,'checkpoint':str(ck)})
    for line in sys.stdin:
        req=json.loads(line)
        state=np.asarray(req['state'],np.float32)
        if state.shape!=(4,) or not np.isfinite(state).all(): raise ValueError('Invalid state')
        images=[]
        for k in views:
            with Image.open(io.BytesIO(base64.b64decode(req[k],validate=True))) as img:
                if img.size!=(224,224): raise ValueError('Expected 224 square images')
                images.append(np.array(img.convert('RGB')))
        start=time.monotonic()
        actions=predict(state,images,req['prompt'])
        emit({'seq':req['seq'],'actions':actions.tolist(),'inference_ms':1000*(time.monotonic()-start)})

if __name__=='__main__': main()
