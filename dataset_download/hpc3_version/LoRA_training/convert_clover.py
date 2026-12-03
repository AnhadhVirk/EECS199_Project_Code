"""Write each reviewed split with the exact LeRobot library installed in v2-train."""
import argparse
import inspect
import json
import os
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from lerobot.common.datasets.lerobot_dataset import LeRobotDataset
from bags import convert

def main():
    p=argparse.ArgumentParser()
    p.add_argument('manifest',type=Path)
    p.add_argument('--lateral',choices=['left','right'],required=True,help='positive lateral direction for both state and action; yaw sign follows lateral')
    a=p.parse_args()
    entries=json.loads(a.manifest.read_text())
    groups={}
    used={}
    for e in entries:
        if e.get('approved') is not True: raise ValueError('Review success and trim, or remove unapproved entries')
        if not e['instruction'].strip() or not e['group'].strip() or e['split'] not in ('train','val','test'):
            raise ValueError('Every entry requires instruction, group and train/val/test split')
        bag=Path(e['bag']).resolve()
        if used.setdefault(bag,e['split'])!=e['split'] or groups.setdefault(e['group'],e['split'])!=e['split']:
            raise ValueError('Bag/session crosses a split')
    if not any(e['split']=='train' for e in entries): raise ValueError('No training episodes')
    root=Path(os.environ['HF_LEROBOT_HOME'])/'local'
    root.mkdir(parents=True,exist_ok=True)
    cam={'dtype':'image','shape':(224,224,3),'names':['height','width','channels']}
    features={'observation.images.front':cam,'observation.images.down':cam.copy(),
              'action':{'dtype':'float32','shape':(4,), 'names':['dx_m','dy_m','dz_m','dyaw_rad']},
              'observation.state':{'dtype':'float32','shape':(4,), 'names':['x_m','y_m','z_m','yaw_deg']}}
    for split in sorted(set(e['split'] for e in entries)):
        name='clover_'+split
        final=root/name
        selected=[e for e in entries if e['split']==split]
        contract={'lateral':a.lateral,'fps':5,'episodes':selected}
        if final.exists():
            if json.loads((final/'conversion.json').read_text())!=contract:
                raise ValueError(f'Changed inputs: use a new destination for {final}')
            print('Already converted:',final);continue
        with tempfile.TemporaryDirectory(dir=root) as staging:
            dest=Path(staging)/name
            ds=LeRobotDataset.create(repo_id='local/'+name,root=dest,fps=5,features=features,use_videos=False,robot_type='clover4')
            for e in selected:
                with tempfile.TemporaryDirectory() as scratch:
                    ep=Path(scratch)/'episode'
                    convert(Path(e['bag']),e,ep,1 if a.lateral=='left' else -1)
                    with np.load(ep/'motion.npz') as tr:
                        for i,(state,action) in enumerate(zip(tr['state'],tr['action'],strict=True)):
                            frame={'observation.state':state,'action':action}
                            for view in ('front','down'):
                                with Image.open(ep/view/f'{i:06d}.png') as img:
                                    frame['observation.images.'+view]=np.array(img)
                            if 'task' in inspect.signature(ds.add_frame).parameters:
                                ds.add_frame(frame,task=e['instruction'])
                            elif 'task' in inspect.signature(ds.save_episode).parameters:
                                ds.add_frame(frame)
                            else:
                                ds.add_frame({**frame,'task':e['instruction']})
                        kw={'task':e['instruction']} if 'task' in inspect.signature(ds.save_episode).parameters else {}
                        ds.save_episode(**kw)
            if hasattr(ds,'finalize'): ds.finalize()
            if json.loads((dest/'meta/info.json').read_text())['codebase_version']!='v2.1':
                raise ValueError('Expected the v2-train LeRobot v2.1 writer')
            (dest/'conversion.json').write_text(json.dumps(contract,indent=2))
            dest.rename(final)
        print(final,flush=True)

if __name__=='__main__': main()
