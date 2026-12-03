"""Run on the Clover Pi. Convert accepted heading increments to a proposed ENU path."""
import json
import math
import rospy
from nav_msgs.msg import Path
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String

def integrate(origin,yaw,actions,lateral):
    x,y,z=origin
    sign={'left':1,'right':-1}[lateral]
    for forward,side,up,turn in actions:
        left=sign*side
        x+=math.cos(yaw)*forward-math.sin(yaw)*left
        y+=math.sin(yaw)*forward+math.cos(yaw)*left
        z+=up
        yaw+=sign*turn
        yield x,y,z,yaw

def main():
    rospy.init_node('clover_chunk_receiver')
    pub=rospy.Publisher('/clover_vla/proposed_path',Path,queue_size=1,latch=False)
    last=[-1.]
    def receive(msg):
        try:
            d=json.loads(msg.data);now=rospy.Time.now().to_sec()
            if not (d['accepted'] and d['frame']=='map' and 0<d['oldest_stamp']<=now<=d['expires_at'] and d['pose_stamp']>last[0]): return
            path=Path();path.header.frame_id='map';path.header.stamp=rospy.Time.from_sec(d['pose_stamp'])
            for i,(x,y,z,h) in enumerate(integrate(d['anchor_xyz'],d['anchor_yaw_rad'],d['actions'],d['lateral']),1):
                if not all(map(math.isfinite,(x,y,z,h))): raise ValueError('Nonfinite waypoint')
                p=PoseStamped();p.header.frame_id='map';p.header.stamp=path.header.stamp+rospy.Duration.from_sec(i*d['dt_s'])
                p.pose.position.x=x;p.pose.position.y=y;p.pose.position.z=z
                p.pose.orientation.w=math.cos(h/2);p.pose.orientation.z=math.sin(h/2)
                path.poses.append(p)
            last[0]=d['pose_stamp'];pub.publish(path)
        except (KeyError,ValueError,TypeError) as e:
            rospy.logwarn_throttle(5,str(e))
    rospy.Subscriber('/clover_vla/action_chunk',String,receive,queue_size=1)
    rospy.spin()
if __name__=='__main__': main()
