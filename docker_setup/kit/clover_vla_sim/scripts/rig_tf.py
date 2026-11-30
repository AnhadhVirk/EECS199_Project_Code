#!/usr/bin/env python3
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rospy
import tf2_ros
from geometry_msgs.msg import TransformStamped
from rig_math import matrix_quat, rpy_matrix, OPTICAL_TO_FLU

rospy.init_node('vla_rig_tf')
with open(rospy.get_param('~rig')) as stream:
    rig = json.load(stream)
transforms = []
for key in ('front', 'down'):
    c = rig[key]
    t = TransformStamped()
    t.header.stamp = rospy.Time.now()
    t.header.frame_id = 'base_link'
    t.child_frame_id = c['optical_frame']
    t.transform.translation.x, t.transform.translation.y, t.transform.translation.z = c['xyz_flu_m']
    q = matrix_quat(rpy_matrix(c['rpy_flu_rad']) @ OPTICAL_TO_FLU)
    t.transform.rotation.x, t.transform.rotation.y, t.transform.rotation.z, t.transform.rotation.w = q
    transforms.append(t)
broadcaster = tf2_ros.StaticTransformBroadcaster()
broadcaster.sendTransform(transforms)
rospy.spin()
