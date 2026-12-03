"""Read format-3 Clover ROS1 synchronized sets, one chunk at a time."""
import argparse
import bz2
import json
import struct
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

TOPICS = {'/front_camera/image_raw':'front', '/main_camera/image_raw':'down',
          '/mavros/local_position/pose':'pose', '/flight_recorder/metadata':'meta'}

def uint(buf, i=0):
    return struct.unpack_from('<I', buf, i)[0]

def fields(buf):
    i = 0
    result = {}
    while i < len(buf):
        n = uint(buf,i)
        k,v = buf[i+4:i+4+n].split(b'=',1)
        result[k] = v
        i += 4+n
    return result

def records(f):
    while n := f.read(4):
        h = fields(f.read(uint(n)))
        size = uint(f.read(4))
        data = f.read(size)
        if len(data) != size:
            raise ValueError('Truncated bag record')
        yield h,data

def messages(path):
    with path.open('rb') as f:
        if f.readline() != b'#ROSBAG V2.0\n':
            raise ValueError(f'{path}: expected ROS1 bag v2')
        h,data = next(records(f))
        index = int.from_bytes(h[b'index_pos'],'little')
        if index == 0:
            raise ValueError(f'{path}: unindexed bag')
        start = f.tell()
        f.seek(index)
        connections = {uint(h[b'conn']):TOPICS.get(h[b'topic'].decode())
                       for h,data in records(f) if h[b'op']==b'\x07'}
        f.seek(start)
        for h,data in records(f):
            if h[b'op'] != b'\x05':
                continue
            fmt = h[b'compression']
            if fmt==b'bz2':
                data=bz2.decompress(data)
            elif fmt==b'lz4':
                from lz4.frame import decompress
                data=decompress(data)
            elif fmt!=b'none':
                raise ValueError(f'Unsupported chunk compression: {fmt!r}')
            for m,payload in records(BytesIO(data)):
                if m[b'op']==b'\x02' and (topic:=connections.get(uint(m[b'conn']))):
                    sec,ns=struct.unpack('<II',m[b'time'])
                    yield topic,sec*10**9+ns,payload

def metadata(path):
    for kind,t,b in messages(path):
        if kind=='meta':
            return json.loads(b[4:4+uint(b)])
    return {}

def image(b):
    i=16+uint(b,12)
    h,w,n=struct.unpack_from('<III',b,i)
    encoding=b[i+12:i+12+n].decode()
    i+=12+n+1
    stride,length=struct.unpack_from('<II',b,i)
    if encoding not in ('rgb8','bgr8') or length!=h*stride:
        raise ValueError(f'Unsupported camera format: {encoding}')
    arr=np.frombuffer(b,np.uint8,length,i+8).reshape(h,stride)[:,:3*w].reshape(h,w,3)
    if encoding=='bgr8':
        arr=arr[:,:,::-1]
    return ImageOps.pad(Image.fromarray(arr),(224,224),method=Image.Resampling.BILINEAR)

def convert(path, entry, destination, lateral):
    # First pass retains only lightweight geometry and header timestamps.
    sets={}
    for k,t,b in messages(path):
        if k=='meta':
            continue
        row=sets.setdefault(t,{})
        if k in row:
            raise ValueError(f'{path}: duplicate {k} in timestamp {t}')
        sec,ns=struct.unpack_from('<II',b,4)
        row[k]=sec+ns*1e-9
        if k=='pose':
            n=uint(b,12)
            if b[16:16+n] != b'map':
                raise ValueError(f'{path}: verify ENU map frame before use')
            row['xyzq']=struct.unpack_from('<7d',b,16+n)
    stamps=sorted(sets)
    if len(stamps)<2 or any(set(sets[t]) != {'pose','xyzq','front','down'} for t in stamps):
        raise ValueError(f'{path}: expected synchronized format-3 image/pose tuples')
    header=np.array([[sets[t][k] for k in ('pose','front','down')] for t in stamps])
    if np.ptp(header,axis=1).max()>.050001:
        raise ValueError(f'{path}: header skew exceeds 50 ms')
    times=header[:,0]-header[0,0]
    if np.any(np.diff(times)<=0): raise ValueError('Nonmonotonic pose timestamps')
    grid=np.arange(float(entry.get('start_s',0)),min(times[-1],float(entry.get('end_s',times[-1])))+1e-8,.2)
    if len(grid)<2 or grid[0]<0: raise ValueError('Invalid reviewed clip interval')
    right=np.clip(times.searchsorted(grid,side='right'),1,len(times)-1)
    if np.max(times[right]-times[right-1])>.15: raise ValueError('Pose gap exceeds 150 ms')
    nearest=np.where(abs(times[right]-grid)<abs(times[right-1]-grid),right,right-1)
    if np.max(abs(header[nearest,1:]-(header[0,0]+grid[:,None])))>.08:
        raise ValueError('Image offset exceeds 80 ms')
    poses=np.asarray([sets[t]['xyzq'] for t in stamps])
    q=poses[:,3:]
    if not np.isfinite(poses).all() or not np.allclose(np.linalg.norm(q,axis=1),1,atol=.02):
        raise ValueError('Invalid pose or quaternion')
    q=q/np.linalg.norm(q,axis=1)[:,None]
    x,y,z,w=q.T
    yaw=np.interp(grid,times,np.unwrap(np.arctan2(2*(w*z+x*y),1-2*(y*y+z*z))))
    pos=np.column_stack([np.interp(grid,times,v) for v in poses[:,:3].T])
    def rotate(p,h):
        return np.column_stack((np.cos(h)*p[:,0]+np.sin(h)*p[:,1],
                                lateral*(-np.sin(h)*p[:,0]+np.cos(h)*p[:,1]),p[:,2]))
    def wrap(rad): return (rad+np.pi)%(2*np.pi)-np.pi
    state=np.column_stack((rotate(pos-pos[0],yaw[0]),lateral*np.rad2deg(wrap(yaw-yaw[0]))))
    actions=np.zeros_like(state)
    actions[:-1]=np.column_stack((rotate(np.diff(pos,axis=0),yaw[:-1]),lateral*wrap(np.diff(yaw))))
    destination.mkdir()
    for k in ('front','down'): (destination/k).mkdir()
    selected={stamps[i]:j for j,i in enumerate(nearest)}
    for k,t,b in messages(path):
        if k in ('front','down') and t in selected:
            image(b).save(destination/k/f'{selected[t]:06d}.png')
    for k in ('front','down'):
        if len(list((destination/k).glob('*.png')))!=len(grid): raise ValueError('Incomplete camera export')
    np.savez(destination/'motion.npz',state=state.astype('f4'),action=actions.astype('f4'))
    print(f'{path.name}: {len(stamps)} sets -> {len(grid)} frames; source span {times[-1]:.2f}s',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('bag_dir',type=Path)
    p.add_argument('manifest',type=Path)
    a=p.parse_args()
    entries=[]
    for path in sorted(a.bag_dir.rglob('*.bag')):
        task=metadata(path).get('task','')
        entries.append(dict(bag=str(path.resolve()),instruction=task,group='',split='',approved=False))
    if not entries: p.error('No bag files')
    with a.manifest.open('x') as f: json.dump(entries,f,indent=2)
