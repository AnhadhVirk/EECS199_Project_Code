#!/usr/bin/env python3
"""Live, asynchronous reference renderer; never sends flight commands.

Gazebo link state has no header. Its ROS time is bracketed around the service
call; images carry the midpoint of that interval, not the RPC receive time.
This is explicitly NOT a deterministic, stepped 20 Hz environment.
"""
import json
import math
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import cv2
import airsim
import rospy
from cv_bridge import CvBridge
from gazebo_msgs.srv import GetLinkState
from sensor_msgs.msg import Image, CameraInfo
from geometry_msgs.msg import PoseStamped, TwistStamped
from std_msgs.msg import String
from rig_math import body_pose_to_airsim, camera_relative_to_airsim, intrinsics, quat_matrix


def xyz(v):
    return [v.x, v.y, v.z]


def xyzw(q):
    return [q.x, q.y, q.z, q.w]


def air_pose(p, q):
    return airsim.Pose(airsim.Vector3r(*p), airsim.Quaternionr(*q))


def air_xyz(v):
    return [v.x_val, v.y_val, v.z_val]


def air_xyzw(q):
    return [q.x_val, q.y_val, q.z_val, q.w_val]


def main():
    rospy.init_node('clover_unreal_renderer')
    if not rospy.get_param('/use_sim_time', False):
        raise RuntimeError('Start the Gazebo simulator with /use_sim_time=true first.')
    with open(rospy.get_param('~rig')) as f:
        rig = json.load(f)
    host = rospy.get_param('~host', '127.0.0.1')
    hz = float(rospy.get_param('~hz', rig['render_hz']))
    if hz <= 0:
        raise ValueError('hz must be positive')
    port = int(rospy.get_param('~port', rig.get('rpc_port', 41451)))
    if not 1 <= port <= 65535:
        raise ValueError('port must be in 1..65535')
    client = airsim.VehicleClient(ip=host, port=port, timeout_value=10)
    if not client.ping():
        raise RuntimeError('Renderer RPC ping failed. Press Play in Unreal.')
    vehicle = rig['vehicle_name']
    if vehicle not in client.listVehicles():
        raise RuntimeError('CloverRig is missing; check settings.json and restart Play.')
    client.simPause(False)
    requests, image_pubs, info_pubs = [], {}, {}
    for key in ('front', 'down'):
        c = rig[key]
        p, q = camera_relative_to_airsim(c)
        client.simSetCameraPose(c['airsim_camera'], air_pose(p, q), vehicle_name=vehicle)
        client.simSetCameraFov(c['airsim_camera'], c['horizontal_fov_deg'], vehicle_name=vehicle)
        requests.append(airsim.ImageRequest(c['airsim_camera'], airsim.ImageType.Scene, False, True))
        image_pubs[key] = rospy.Publisher('/vla/'+key+'/image_raw', Image, queue_size=1)
        info_pubs[key] = rospy.Publisher('/vla/'+key+'/camera_info', CameraInfo, queue_size=1)
    meta_pub = rospy.Publisher('/vla/render/meta', String, queue_size=10)
    pose_pub = rospy.Publisher('/vla/render/source_pose', PoseStamped, queue_size=10)
    twist_pub = rospy.Publisher('/vla/render/source_twist', TwistStamped, queue_size=10)
    rospy.wait_for_service('/gazebo/get_link_state', timeout=30)
    get_state = rospy.ServiceProxy('/gazebo/get_link_state', GetLinkState)
    cv_bridge = CvBridge()
    sequence, epoch, last_stamp = 0, 0, None
    rospy.loginfo('Rendering %s at up to %.1f image pairs/wall-second', rig['gazebo_link'], hz)
    while not rospy.is_shutdown():
        started = time.monotonic()
        t0 = rospy.Time.now().to_sec()
        state = get_state(link_name=rig['gazebo_link'], reference_frame='world')
        t1 = rospy.Time.now().to_sec()
        if not state.success:
            raise RuntimeError(state.status_message)
        if t1 < t0 or t1 <= 0:
            time.sleep(0.1)
            continue
        stamp = (t0+t1)/2
        if stamp == last_stamp:
            time.sleep(0.02)
            continue
        if last_stamp is not None and stamp < last_stamp:
            epoch += 1
            rospy.logwarn('Simulation time reset; starting a new metadata epoch.')
        source = state.link_state
        p, q = body_pose_to_airsim(xyz(source.pose.position), xyzw(source.pose.orientation), rig)
        client.simSetVehiclePose(air_pose(p, q), ignore_collision=True, vehicle_name=vehicle)
        # Both requests use the same stationary render rig pose in this RPC call.
        responses = client.simGetImages(requests, vehicle_name=vehicle)
        elapsed = time.monotonic()-started
        if len(responses) != 2:
            raise RuntimeError('Renderer did not return both cameras')
        arrival_sim = rospy.Time.now().to_sec()
        if arrival_sim < t1:
            last_stamp = None
            epoch += 1
            continue  # A reset during rendering invalidates this pair.
        ros_stamp = rospy.Time.from_sec(stamp)
        metadata = {'sequence': sequence, 'epoch': epoch, 'stamp': stamp,
                    'source_time_interval_s': [t0, t1],
                    'source_time_rule': 'midpoint of ROS times around unstamped GetLinkState service',
                    'position': xyz(source.pose.position), 'quaternion_xyzw': xyzw(source.pose.orientation),
                    'world_linear_velocity': xyz(source.twist.linear),
                    'world_angular_velocity': xyz(source.twist.angular),
                    'render_wall_seconds': elapsed, 'arrival_sim_time': arrival_sim,
                    'observation_age_sim_seconds': arrival_sim-stamp, 'cameras': {}}
        prepared = []
        for key, response in zip(('front', 'down'), responses):
            c = rig[key]
            if response.width != rig['width'] or response.height != rig['height']:
                raise RuntimeError('Image size mismatch: regenerate and install airsim_settings.json.')
            if not response.image_data_uint8:
                raise RuntimeError('Empty image returned: '+str(response.message))
            # Decode PNG; avoids undocumented raw-buffer BGR/RGB/vertical-flip assumptions.
            bgr = cv2.imdecode(np.frombuffer(response.image_data_uint8, dtype=np.uint8), cv2.IMREAD_COLOR)
            if bgr is None:
                raise RuntimeError('Invalid PNG image')
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            msg = cv_bridge.cv2_to_imgmsg(rgb, encoding='rgb8')
            msg.header.stamp, msg.header.seq, msg.header.frame_id = ros_stamp, sequence, c['optical_frame']
            info = CameraInfo()
            info.header = msg.header
            info.width, info.height = rig['width'], rig['height']
            fx, fy, cx, cy = intrinsics(info.width, info.height, c['horizontal_fov_deg'])
            info.distortion_model, info.D = 'plumb_bob', [0.]*5
            info.K = [fx, 0., cx, 0., fy, cy, 0., 0., 1.]
            info.R = [1., 0., 0., 0., 1., 0., 0., 0., 1.]
            info.P = [fx, 0., cx, 0., 0., fy, cy, 0., 0., 0., 1., 0.]
            rp, rq = camera_relative_to_airsim(c)
            expected_p = np.asarray(p) + quat_matrix(q) @ rp
            expected_r = quat_matrix(q) @ quat_matrix(rq)
            got_p, got_q = air_xyz(response.camera_position), air_xyzw(response.camera_orientation)
            position_error = float(np.linalg.norm(expected_p-got_p))
            angle_error = math.degrees(math.acos(float(np.clip((np.trace(expected_r.T @ quat_matrix(got_q))-1)/2, -1, 1))))
            metadata['cameras'][key] = {'airsim_timestamp_ns': int(response.time_stamp),
                'position_ned_m': got_p, 'quaternion_ned_xyzw': got_q,
                'position_error_m': position_error, 'angle_error_deg': angle_error}
            if position_error > 0.02 or angle_error > 1.0:
                raise RuntimeError('Camera pose mismatch for '+key+'; verify origin, pawn and extrinsics before collecting data.')
            prepared.append((key, msg, info))
        pose = PoseStamped()
        pose.header.stamp, pose.header.seq, pose.header.frame_id = ros_stamp, sequence, 'gazebo_world'
        pose.pose = source.pose
        twist = TwistStamped()
        twist.header, twist.twist = pose.header, source.twist
        pose_pub.publish(pose)
        twist_pub.publish(twist)
        meta_pub.publish(String(data=json.dumps(metadata)))
        for key, msg, info in prepared:
            image_pubs[key].publish(msg)
            info_pubs[key].publish(info)
        if arrival_sim-stamp > 0.2:
            rospy.logwarn_throttle(5, 'Rendered observations exceed 0.2 s simulation age; reduce load or move renderer.')
        last_stamp = stamp
        sequence += 1
        time.sleep(max(0., 1./hz-(time.monotonic()-started)))


if __name__ == '__main__':
    try:
        main()
    except rospy.ROSInterruptException:
        pass
