# Draft RCIC request: Ubuntu 20.04 Clover/Gazebo image and GPU rendering

This draft has not been sent. Replace the project path and include the complete starter kit so the recipe's relative file inputs resolve.

Subject: Singularity build and Vulkan/OpenGL support for Clover drone simulation

I am developing a COEX Clover 4 vision-language-action simulation pipeline. Gazebo Classic/PX4 provide drone dynamics; an Unreal/Colosseum ComputerVision scene provides forward/downward RGB images.

Could you help build or approve the attached Ubuntu 20.04 dependency SIF and confirm an appropriate rendering GPU configuration?

The requested baseline is ROS Noetic, Gazebo Classic 11, PX4 v1.13.3 and the pinned Clover revision in the guide. The definition is `hpc3/clover20.def`, built from the kit root with `linux/install_dependencies.sh` and `linux/install_bridge.sh` present. It installs no host NVIDIA driver and contains no Epic-licensed engine/source/assets. It is an unbuilt reference recipe and may need adjustments for archived package repositories.

Proposed persistent path: `/pub/MY_UCINETID/clover_vla/images/clover20.sif`.

I will build Clover as an ordinary user inside an allocation into job-local `/work/stack`, archive it, and restore it at the same path per job. A separately built, licensed UE4.27.2 Linux package with matching Colosseum plugin will run in ComputerVision mode.

Could you confirm:

1. Whether an allocated L40S node supports offscreen Vulkan rendering in Singularity, and which module/image/graphics-library bindings you recommend.
2. Whether NVIDIA ICD files and GL/Vulkan libraries are available to a Focal container; CUDA visibility alone is insufficient for this renderer.
3. How to ensure Unreal's Vulkan adapter selection uses only my allocated GPU when CUDA and Vulkan enumerate devices differently.
4. Whether hardware OpenGL/X is available for Gazebo camera sensors. My initial fallback is Xvfb/Mesa CPU rendering for the down camera.
5. The preferred placement/isolation for a single PX4 instance using its default simulator/MAVLink ports on shared nodes, or the supported alternative if those ports conflict.
6. The appropriate allocated GPU partition/account for production, after a one-GPU interactive graphics test.

I will keep image sequences/build intermediates in Slurm-provided TMPDIR, persist completed bags/tar shards to /pub, and use sbatch for production. The initial budget is one GPU, eight CPU cores, 32 GB RAM and 80 GB local scratch, adjusted after measuring actual use.

Build references:
- https://rcic.uci.edu/software/user-installed.html
- https://copterexpress.github.io/clover-vuepress/en/simulation_native.html
- https://github.com/CopterExpress/clover_vm/blob/master/scripts/install_software.sh
- https://github.com/CodexLabsLLC/Colosseum/tree/9b00dbf66d1979fab5f9900a4a7edb54482e2db4
- https://docs.sylabs.io/guides/3.11/user-guide/gpu.html

For an error report I will attach the job ID, node, module version, GPU/driver output, container checksum, Vulkan output and Unreal log.

