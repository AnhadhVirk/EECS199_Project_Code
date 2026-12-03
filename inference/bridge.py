"""ROS Noetic ground-station bridge. Publishes validated predicted motion as data."""
import argparse,base64,io,json,math,os,select,shlex,subprocess,threading,time,uuid
import numpy as np
from PIL import Image as PILImage,ImageOps
import rospy,message_filters
from cv_bridge import CvBridge
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image
from std_msgs.msg import String

def reply(proc,timeout):
    if not select.select([proc.stdout],[],[],timeout)[0]: raise TimeoutError('SSH/inference timeout')
    line=proc.stdout.readline()
    if not line: raise RuntimeError('Remote worker exited; see stderr')
    return json.loads(line)

def encode(img):
    rgb=PILImage.fromarray(img)
    rgb=ImageOps.pad(rgb,(224,224),method=getattr(PILImage,'Resampling',PILImage).BILINEAR,color=(0,0,0))
    f=io.BytesIO();rgb.save(f,format='PNG')
    return base64.b64encode(f.getvalue()).decode()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ssh',required=True);p.add_argument('--account',required=True)
    p.add_argument('--remote-dir',required=True);p.add_argument('--prompt',required=True)
    p.add_argument('--kind',choices=['lora','full'],default='lora')
    p.add_argument('--experiment',default='clover-lora')
    p.add_argument('--lateral',choices=['left','right'],help='required for full checkpoint; read automatically for LoRA')
    p.add_argument('--max-age-ms',type=float,default=200)
    p.add_argument('--log',required=True,help='new JSONL file')
    a=p.parse_args(rospy.myargv()[1:])
    if a.max_age_ms<=0 or not a.prompt.strip(): p.error('Set a positive freshness budget and a prompt')
    cmd=['srun','-p','free-gpu32','-A',a.account,'--gres=gpu:RTX6000:1','-N1','-n1','-c8','--mem=64G','-t','02:00:00',
         'bash',a.remote_dir.rstrip('/')+'/hpc.sh','--kind',a.kind,'--experiment',a.experiment]
    proc=subprocess.Popen(['ssh','-T','-o','ServerAliveInterval=15',a.ssh,'bash -lc '+shlex.quote('exec '+shlex.join(cmd))],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        startup=reply(proc,7200)
        print("GPU ready:",startup,flush=True)
        lateral=startup['lateral'] or a.lateral
        if lateral is None or (a.lateral and a.lateral!=lateral): raise ValueError('Check lateral convention against training')
        sign=1 if lateral=='left' else -1
        rospy.init_node('clover_hpc_policy')
        pub=rospy.Publisher('/clover_vla/action_chunk',String,queue_size=1,latch=False)
        lock=threading.Lock(); latest=[None]
        def sync(front,down,pose):
            with lock: latest[0]=(front,down,pose,time.monotonic())
        subs=[message_filters.Subscriber(topic,cls,queue_size=1,buff_size=2**21) for topic,cls in
              [('/front_camera/image_raw',Image),('/main_camera/image_raw',Image),('/mavros/local_position/pose',PoseStamped)]]
        ats=message_filters.ApproximateTimeSynchronizer(subs,8,.05);ats.registerCallback(sync)
        cv=CvBridge(); origin=None;prev_stamp=-1;seq=0; session=uuid.uuid4().hex
        with open(a.log,'x',buffering=1) as log:
            print(json.dumps(dict(startup,session=session,lateral=lateral,prompt=a.prompt)),file=log)
            while not rospy.is_shutdown():
                with lock: item=latest[0]
                if item is None: time.sleep(.01);continue
                front,down,pose,arrival=item
                stamp=pose.header.stamp.to_sec()
                if stamp==prev_stamp: time.sleep(.005);continue
                if stamp<prev_stamp: raise ValueError('Pose clock reset; restart the episode')
                prev_stamp=stamp
                if pose.header.frame_id!='map': raise ValueError('Expected ENU map pose')
                stamps=[m.header.stamp.to_sec() for m in (front,down,pose)]
                age=rospy.Time.now().to_sec()-min(stamps)
                if min(stamps)<=0 or rospy.Time.now().to_sec()<max(stamps) or age*1000>a.max_age_ms:
                    rospy.logwarn_throttle(5,'Stale/future observation; check ROS clock synchronisation');continue
                pos=pose.pose.position;q=pose.pose.orientation
                xyz=np.array([pos.x,pos.y,pos.z])
                quat=np.array([q.x,q.y,q.z,q.w]); norm=np.linalg.norm(quat)
                if not np.isfinite(xyz).all() or not abs(norm-1)<.02: raise ValueError('Invalid pose')
                x,y,z,w=quat/norm
                yaw=math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
                if origin is None: origin=xyz.copy(),yaw
                dx,dy,dz=xyz-origin[0];h=origin[1]
                state=[math.cos(h)*dx+math.sin(h)*dy,sign*(-math.sin(h)*dx+math.cos(h)*dy),dz,sign*math.degrees((yaw-h+math.pi)%(2*math.pi)-math.pi)]
                seq+=1; start=time.monotonic()
                req=dict(seq=seq,state=state,prompt=a.prompt)
                for k,msg in [('front',front),('down',down)]:
                    if k in startup['views']: req[k]=encode(cv.imgmsg_to_cv2(msg,'rgb8'))
                proc.stdin.write((json.dumps(req)+'\n').encode());proc.stdin.flush()
                res=reply(proc,10)
                actions=np.asarray(res['actions'],dtype=float)
                if res['seq']!=seq or actions.shape!=(startup['horizon'],4) or not np.isfinite(actions).all(): raise ValueError('Invalid reply')
                age_ms=max((rospy.Time.now().to_sec()-min(stamps))*1000,(time.monotonic()-arrival)*1000)
                usable=0<=age_ms<=a.max_age_ms
                record=dict(res,session=session,pose_stamp=stamp,oldest_stamp=min(stamps),age_ms=age_ms,accepted=usable,dt_s=.2,
                            frame='map',anchor_xyz=xyz.tolist(),anchor_yaw_rad=yaw,lateral=lateral,
                            expires_at=min(stamps)+a.max_age_ms/1000)
                data=json.dumps(record,allow_nan=False)
                print(data,file=log)
                if usable: pub.publish(data)
                else: rospy.logwarn_throttle(5,'Prediction missed freshness budget; see JSONL')
                time.sleep(max(0,.2-(time.monotonic()-start)))
    finally:
        proc.stdin.close()
        if proc.poll() is None: proc.terminate()
if __name__=='__main__': main()
