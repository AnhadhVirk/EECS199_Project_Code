#!/usr/bin/env python3
"""SIMULATION ONLY: take off 1 m, move forward 1 m, land. No real-drone use."""
import json
import math
import time
import rospy
from clover import srv
from std_srvs.srv import Trigger
from std_msgs.msg import String


def main():
    rospy.init_node('clover_sim_smoke_flight')
    if not rospy.get_param('/use_sim_time', False):
        raise RuntimeError('Refusing to run without Gazebo simulation time')
    for service in ('/gazebo/get_link_state', '/navigate', '/get_telemetry', '/land'):
        rospy.wait_for_service(service, timeout=30)
    nav = rospy.ServiceProxy('/navigate', srv.Navigate)
    telemetry = rospy.ServiceProxy('/get_telemetry', srv.GetTelemetry)
    land = rospy.ServiceProxy('/land', Trigger)
    log = rospy.Publisher('/vla/action_log', String, queue_size=10, latch=True)

    def move(**kwargs):
        result = nav(yaw=float('nan'), speed=0.3, **kwargs)
        log.publish(String(data=json.dumps({'stamp': rospy.Time.now().to_sec(), 'navigate': kwargs, 'success': result.success})))
        if not result.success:
            raise RuntimeError(result.message)
        deadline = time.monotonic()+120
        while not rospy.is_shutdown() and time.monotonic() < deadline:
            t = telemetry(frame_id='navigate_target')
            distance = math.sqrt(t.x*t.x+t.y*t.y+t.z*t.z)
            if math.isfinite(distance) and distance < 0.15:
                return
            time.sleep(0.1)
        raise RuntimeError('Arrival timed out')

    airborne = False
    try:
        airborne = True
        move(x=0., y=0., z=1., frame_id='body', auto_arm=True)
        move(x=1., y=0., z=0., frame_id='body', auto_arm=False)
    finally:
        if airborne:
            result = land()
            rospy.loginfo('Land command: %s', result)
            log.publish(String(data=json.dumps({'stamp': rospy.Time.now().to_sec(), 'land': True, 'success': result.success})))
    deadline = time.monotonic()+120
    while not rospy.is_shutdown() and time.monotonic() < deadline:
        if not telemetry().armed:
            rospy.loginfo('Simulation flight complete and disarmed')
            return
        time.sleep(0.2)
    raise RuntimeError('Landing/disarming not confirmed; inspect PX4 status')


if __name__ == '__main__':
    main()
