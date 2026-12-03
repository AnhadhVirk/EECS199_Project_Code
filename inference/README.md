# OpenPI inference on UCI HPC3 with a ROS Noetic Clover

Copy this folder to HPC3 and the Linux ground station. Only chunk_receiver.py is needed on the drone. The ground station needs access to the Clover ROS master over the local network and SSH access to HPC3 (campus network/VPN and Duo as applicable). The Slurm job is launched over a single outbound SSH session and loads the checkpoint once. No public inference port, inbound connection to the robot or OpenPI installation on the Pi is required. Remote shell startup files must keep stdout clean for noninteractive sessions.

## Cluster

The ground-station bridge requests the HPC3 `free-gpu32` partition.

The default SIF, dataset and trained checkpoints are under /pub/$USER/uavflow, using the layout from Clover_HPC3.zip. Set BASE or TRAIN_SIF in the **remote** environment for a different location. The worker reads the selected completed run's horizon, parameters and assets. For LoRA it also verifies the conversion.json hash against training and uses its lateral sign convention. For a full-only experiment specify --kind full --experiment uavflow-full and explicitly supply --lateral left or right on the bridge after checking the parent convention. Full mode feeds front only; the ROS bridge still synchronises both cameras, matching this Clover installation. A downloaded HF snapshot alone needs its matching run config/adapter and a loader change; the supplied launcher uses the local HPC3 training output.

## Ground station

Use a ROS Noetic Linux ground station or a Linux ROS environment with bidirectional LAN reachability to the Pi. Required Python 3 modules: rospy, message_filters, sensor_msgs, geometry_msgs, std_msgs, cv_bridge, Pillow and numpy. Use Python 3.8 or later. Set ROS_MASTER_URI to the Clover ROS master, and ROS_IP to the ground station's own IP on the Clover LAN. Clock synchronisation matters for both latency and expiry. Check receipt of real messages using rostopic hz and check time offsets. A ROS topic list alone does not demonstrate working sensor transport.

For a recorded-bag test use an isolated local ROS master. Set /use_sim_time true, start the bridge and receiver, wait for the GPU job to load/warm up, then play the bag once with rosbag play --clock. A bag that starts before GPU warm-up may finish before inference is ready. For live tests use the drone's ROS master and system time. Begin a new bridge session at the intended episode origin, since pose-relative state is anchored to the first accepted observation. Do not reset local pose or ROS time mid-episode.

    source /opt/ros/noetic/setup.bash
    python3 bridge.py --ssh anhadhv@hpc3.rcic.uci.edu --account YOUR_SLURM_ACCOUNT \
      --remote-dir /pub/anhadhv/Clover_Inference --kind lora --experiment clover-lora \
      --prompt 'Hover over the black box' --log trial01.jsonl

After the credential prompts the client waits for Slurm allocation and model warm-up. Use squeue -u "$USER" on HPC3 for job state. Stop with Ctrl-C and check squeue; cancel your job explicitly with scancel JOBID if necessary. Each run writes a new JSONL file. The terminal carries diagnostics. A 10-second unanswered inference request ends the session. Only one request is in flight; the next request uses the latest synchronized tuple. The default 200 ms budget is a trial criterion, not a measured safe bound. Missed replies go in the JSONL with accepted=false.

## Clover Pi

    source /opt/ros/noetic/setup.bash
    python3 chunk_receiver.py

The incoming /clover_vla/action_chunk (std_msgs/String carrying JSON) includes the raw physical increments, interval, sequence, session, sensor timestamp, capture pose, sign convention and expiration. The receiver rejects expired and reordered observations, then publishes /clover_vla/proposed_path (nav_msgs/Path in map). It needs rospy, std_msgs, nav_msgs and geometry_msgs. Inspect the path in RViz or with rostopic echo. Neither node arms the vehicle or calls motion services.

## Timing and flight integration

Compare action rows on replay with the bag's subsequent displacement using the same frame convention. Check path orientation for a known turn and sideways translation. Read inference_ms and age_ms separately. For N replies, the missed fraction is count(accepted=false)/N; rejected input frames before inference are additional gaps. Also record accepted command interarrival times on the Pi, which include the last local ROS hop. The expiry applies to accepting an observation-based proposal and must also be enforced by any controller that latches a proposal. An outbound inference job can pause because of congestion, JIT, disconnection or the Slurm time limit.

The proposed path can feed the lab's local supervisory controller after SITL verification. On each control tick it should use only an unexpired, bounded target from a newer observation, enforce the lab's flight volume, speed and yaw constraints, and switch to its locally defined hold/abort behaviour on stale input or tracking loss. A valid operator-controlled flight mode, independent PX4 setpoint stream and tested manual override belong on the drone/local controller. Use the first waypoint for receding-horizon operation initially and replace it with each newer observation. Never interpret these displacements as raw thrust, RC channels or velocities. Run the physical trial only after the supervisor and link-loss behaviour work in SITL.
