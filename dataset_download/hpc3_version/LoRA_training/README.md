# Clover LoRA after UAV-Flow full fine-tuning, UCI HPC3

Extract this folder on HPC3 and run submission commands from inside it. The jobs reuse the existing v2-train.sif. The default BASE is /pub/$USER/uavflow. job.sh binds BASE as /work. Your existing training job may keep running while you inspect and convert the bags. The parent experiment must finish before publication or LoRA.

## 1. Publish the full model

In your original training directory or this folder, use the same BASE, experiment name and CPU Slurm account as your full training job. The publisher expects training/runs/uavflow-full/complete, run_config.json, and the final checkpoints/pi05_uavflow/uavflow-full/<steps minus 1> folder. For 30,000 updates this is 29999. A committed intermediate save such as 500/ is insufficient for this publisher. Check the full run log if the completion marker is absent.

Log in once on HPC3 with a Hugging Face token allowed to write to your namespace. The launcher uses the token file under ~/.cache/huggingface/token. With the converter environment from the original kit:

    env -u HF_HOME -u HF_TOKEN_PATH XDG_CACHE_HOME="$HOME/.cache" "/pub/$USER/envs/uavflow-convert/bin/huggingface-cli" login

Set GPU_ACCOUNT and CPU_ACCOUNT to your lab's gpu32 and standard Slurm accounts. Set MODEL_REPO to a **new, dedicated model repository** in your HF namespace.

    export BASE="/pub/$USER/uavflow"
    export MODEL_REPO="YOUR_HF_USERNAME/pi05-uavflow-full"
    sbatch -A "$CPU_ACCOUNT" publish.sbatch uavflow-full "$MODEL_REPO"

If full training is running, schedule that same job with --dependency=afterok:FULL_TRAIN_JOB_ID before publish.sbatch. Default visibility is private. Append --public only for public release. The upload includes inference params, normalisation assets, run configuration, adapter and model card. The Slurm output prints a commit URL on success. Check Files and versions at that commit for params/ and assets/openpi/norm_stats.json. LoRA reads the same finalized checkpoint from /pub and can start independently of the upload.

## 2. Review and convert the demonstrations

Put the ROS1 recorder bags under $BASE/clover/bags. Paths recorded in the manifest should use /work rather than the host /pub path. On a CPU compute allocation, generate the manifest once:

    mkdir -p "$BASE/clover/bags"
    bash job.sh bags.py /work/clover/bags /work/clover/episodes.json

Edit $BASE/clover/episodes.json. The generator reads the actual recorder task for each bag. Correct typos, trim idle/setup/interventions with start_s and end_s (seconds from the first paired pose), and mark reviewed successful clips approved=true. Remove rejected clips. If one task spans multiple bag fragments, join/align them first; this importer expects a complete task clip per entry. Assign each entry a session/environment group and an explicit split: train, val or test. Keep all clips from one session/setup in the same split. For ~100 flights, aim for roughly 80/10/10 when there are enough independent groups. For a format-only pilot, a reviewed train-only entry works; use independent groups to estimate performance later.

The sample has both RGB topics and a map pose. Its task field reads “HoHover over the black box then land”. Review the flight to confirm the intended manoeuvre and landing outcome. The sample preview uses the whole clip and the Clover forward/left/up convention. Its filename timestamp does not establish task success.

The parent training converter used preprocessed_logs columns [0,1,2,4] as state and successive raw pose differences in each step's heading frame as actions. Confirm the **axis signs of the parent labels** with a known lateral flight and turn before choosing --lateral. For example, inspect the sign of nonzero dy on a known leftward translation and dyaw on a known CCW turn in the converted UAV-Flow data. Positive left + positive CCW means left. Positive right + positive clockwise means right. The two options assume positive forward and up throughout. Verify z increases over an ascent and that state positions are expressed relative to the initial heading. If either contract differs, adjust bags.py to match before training. This check matters because MAVROS gives ENU/map poses and two datasets can have the same four column names and opposite yaw signs.

For a confirmed left-positive parent:

    sbatch -A "$CPU_ACCOUNT" convert.sbatch /work/clover/episodes.json --lateral left

For right-positive use --lateral right. The conversion job emits $BASE/lerobot/local/clover_train and (if present) clover_val and clover_test. A manifest change requires a fresh export path or archiving the previous split directories before re-export. Identical manifests can reuse completed splits. If bag contents change in place, archive and re-export affected splits as well.

Each 5 Hz row contains separate 224-square RGB images, state [x0,y0,z0,relative_yaw_deg] in the starting heading frame and action [dx,dy,dz,dyaw_rad] in the current level heading frame. The labels are achieved displacements derived from poses; IMU or velocity readings are not used as replacement pilot commands. The final row has a zero action. The 5 Hz grid uses interpolated position/unwrapped yaw and nearby paired camera frames. The reader expects the synchronized format-3 ROS1 bag layout of the attachment. The writer uses the installed LeRobot v2.1 API in the same SIF as training. For a first run check the number of converted episodes and inspect footage, axis signs, timing and split membership before scaling up.

## 3. Start the JAX LoRA pilot

    sbatch -A "$GPU_ACCOUNT" lora.sbatch --parent uavflow-full --experiment clover-pilot --steps 2 --save-every 1

After the pilot completes, start a new experiment name. Example starting budget:

    sbatch -A "$GPU_ACCOUNT" lora.sbatch --parent uavflow-full --experiment clover-lora --batch 4 --steps 500 --save-every 250

The LoRA job starts from the full experiment's local final params, restores its observation/action normalisation and horizon, and starts a fresh optimiser. Front and down are mapped to base_0_rgb and left_wrist_0_rgb with both masks true. The third slot stays masked. The camera-slot names are identifiers. Both LoRA variants and OpenPI's matching freeze filter are enabled, and EMA is disabled for this stage. The job requests one RTX6000 and 128 GB of host RAM. The launcher preserves the checkpoint path across jobs. Repeat the same invocation to resume a committed Clover checkpoint.

500 updates with batch 4 is a pilot-sized budget of 2,000 sampled windows. Use meta/info.json total_frames to select steps: approximately epochs × training_frames / global_batch. Run held-out evaluation on entire sessions (action error and task success); the supplied trainer performs training only. Keep the 5 Hz cadence, axis signs, dual-view mapping and saved normalization when evaluating checkpoints. The output path is $BASE/training/checkpoints/pi05_clover_lora/EXPERIMENT/STEP/. Use train_lora.make_config and clover_policy.py when loading the resulting checkpoint. The included publish.sbatch publishes only the full UAV-Flow experiment.
