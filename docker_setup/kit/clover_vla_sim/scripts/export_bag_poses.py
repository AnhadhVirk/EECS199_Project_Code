#!/usr/bin/env python3
"""Export an approximately time-sampled pose trace for static-scene rerendering.

Gazebo LinkStates has no header. The bag receive time is explicitly approximate.
Run in the ROS Noetic environment. This does not create new trajectories.
"""
import argparse
import json
import rosbag

p = argparse.ArgumentParser()
p.add_argument('bag'); p.add_argument('output')
p.add_argument('--link', default='clover::base_link')
p.add_argument('--hz', type=float, default=20)
a = p.parse_args()
if a.hz <= 0:
    p.error('--hz must be positive')
last = None
count = 0
with rosbag.Bag(a.bag) as bag, open(a.output, 'x') as out:
    for _, msg, t in bag.read_messages(topics=['/gazebo/link_states']):
        sec = t.to_sec()
        if last is not None and sec < last:
            raise RuntimeError('Time reset inside bag; split into separate episodes before export.')
        if last is not None and sec-last < 1/a.hz-1e-6:
            continue
        if a.link not in msg.name:
            continue
        i = msg.name.index(a.link)
        pose = msg.pose[i]
        row = {'stamp': sec, 'source_time_rule': 'bag receive time of unstamped gazebo LinkStates',
               'position': [pose.position.x, pose.position.y, pose.position.z],
               'quaternion_xyzw': [pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w]}
        out.write(json.dumps(row)+'\n')
        count += 1
        last = sec
if count == 0:
    raise RuntimeError('No matching link states found')
print('Exported', count, 'poses; retain original bag for actions, estimates and sensor data.')
