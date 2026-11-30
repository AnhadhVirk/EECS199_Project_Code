#!/usr/bin/env python3
"""Replay a recorded pose trace through a STATIC Unreal scene; no ROS needed."""
import argparse
import json
import time
from pathlib import Path
import airsim
from rig_math import body_pose_to_airsim, camera_relative_to_airsim

p = argparse.ArgumentParser()
p.add_argument('trace'); p.add_argument('output')
p.add_argument('--rig', default=str(Path(__file__).resolve().parents[1]/'config/rig.json'))
p.add_argument('--host', default='127.0.0.1')
p.add_argument('--port', type=int, default=None)
p.add_argument('--settle', type=float, default=0.1)
a = p.parse_args()
if a.settle < 0:
    p.error('--settle must be nonnegative')
rig = json.loads(Path(a.rig).read_text())
port = a.port if a.port is not None else int(rig.get('rpc_port', 41451))
if not 1 <= port <= 65535:
    p.error('--port must be in 1..65535')
dest = Path(a.output)
dest.mkdir(parents=True, exist_ok=False)
for key in ('front', 'down'):
    (dest/key).mkdir()
client = airsim.VehicleClient(ip=a.host, port=port, timeout_value=20)
assert client.ping()
vehicle = rig['vehicle_name']
assert vehicle in client.listVehicles()
client.simPause(False)
requests = []
for key in ('front', 'down'):
    cam = rig[key]
    pos, quat = camera_relative_to_airsim(cam)
    client.simSetCameraPose(cam['airsim_camera'], airsim.Pose(airsim.Vector3r(*pos), airsim.Quaternionr(*quat)), vehicle_name=vehicle)
    client.simSetCameraFov(cam['airsim_camera'], cam['horizontal_fov_deg'], vehicle_name=vehicle)
    requests.append(airsim.ImageRequest(cam['airsim_camera'], airsim.ImageType.Scene, False, True))
with open(a.trace) as src, (dest/'frames.jsonl').open('w') as meta:
    for i, line in enumerate(src):
        row = json.loads(line)
        pos, quat = body_pose_to_airsim(row['position'], row['quaternion_xyzw'], rig)
        client.simSetVehiclePose(airsim.Pose(airsim.Vector3r(*pos), airsim.Quaternionr(*quat)), True, vehicle_name=vehicle)
        # Discard a warm-up capture after teleporting; no real-time-rate claim.
        client.simGetImages(requests, vehicle_name=vehicle)
        time.sleep(a.settle)
        responses = client.simGetImages(requests, vehicle_name=vehicle)
        if len(responses) != 2:
            raise RuntimeError('Expected two images')
        row['images'] = {}
        for key, response in zip(('front', 'down'), responses):
            if response.width != rig['width'] or response.height != rig['height'] or not response.image_data_uint8:
                raise RuntimeError('Invalid image; check settings.json')
            relative = key+'/'+str(i).zfill(8)+'.png'
            (dest/relative).write_bytes(bytes(response.image_data_uint8))
            row['images'][key] = {'file': relative, 'airsim_timestamp_ns': int(response.time_stamp)}
        row['render_mode'] = 'offline_static_scene_pose_replay'
        meta.write(json.dumps(row)+'\n')
print('Saved images to', dest)
