# UAVFlow++ TGRPO prerequisites and boundary

TGRPO means **Tail-Aware GRPO** in UAVFlow++; the user's spelling TRGPO is treated as that method. The accompanying image prepares the public FlowVLA and UAV-Flow-Eval dependencies, not an invented RL trainer.

Pinned repository: https://github.com/buaa-colalab/UAV-Flow/tree/db77227379f07ff50eb111130b89063945459804
Paper: https://arxiv.org/html/2611.17163v1

The pinned `UAV-Flow-Eval/README.md` states: "The RL training algorithm is supplied separately."

## Installed

- `/opt/uav-flow`: pinned upstream source, configurations and example launch scripts.
- `/opt/flow-venv` (Python 3.12): upstream FlowVLA requirements, including Torch 2.7.1, Transformers 5.3.0, PEFT, Accelerate, DeepSpeed and attention dependencies. DeepSpeed optional ops are not precompiled (`DS_BUILD_OPS=0`); runtime/JIT operation must be validated for the selected GPU.
- `/opt/eval-venv` (Python 3.11): upstream evaluation package, Gym/UnrealCV dependencies and `uav-flow train-env` command.
- CUDA development toolkit 12.6, native compiler tools and graphics runtime utilities.

These environments are separate from pi0.5's JAX/Torch environment; they do not share packages. Upstream requirement files pin direct dependencies but do not fully lock all transitive dependencies. Preserve the successful image digest and capture `uv pip freeze --python ...` for the experiment.

## First checks inside the TGRPO Pod

```bash
/opt/flow-venv/bin/python -c 'import torch, transformers, accelerate, peft; print(torch.__version__, transformers.__version__, torch.cuda.is_available())'
/opt/eval-venv/bin/uav-flow --help
/opt/eval-venv/bin/uav-flow train-env --help
```

The upstream simulation package is **UnrealCV/UnrealZoo**, distinct from the Clover Colosseum/AirSim scene. Download the matching Linux scene and model files yourself using upstream instructions. This kit does not bundle them or assume they are interchangeable.

As the `trainer` user, copy `/opt/uav-flow/UAV-Flow-Eval/configs/example.toml` into `/workspace/config/rl.toml`, and configure the actual absolute scene path, output directory, allocated Vulkan GPU indices and unused ports. Use persistent paths. Then inspect, before starting:

```bash
/opt/eval-venv/bin/uav-flow train-env start --settings /workspace/config/rl.toml --dry-run
```

Use the upstream `train-env start/status/stop` commands after validating that plan. UE must run as an ordinary user. No environment service is automatically started. Do not publish unauthenticated simulator/control APIs; use local/private connections or SSH tunnels where appropriate.

## Still required for TGRPO on pi0.5

1. Obtain an actual TGRPO trainer or implement and verify the paper's objective. Released model weights are not a trainer.
2. Adapt the flow-matching pi0.5 action distribution to the chosen RL loss, including consistent old/new-policy probability estimates or a justified alternative. Discrete FlowVLA token log-probabilities are not interchangeable with pi0.5's continuous flow outputs.
3. Implement grouped rollouts, task resets, task-conditioned rewards, termination and replay/logging. Keep group initial conditions and observations controlled.
4. Provide the pi0.5 observation/action interface and the simulator API adapter. The Clover bridge alone supplies images/poses; it is not a Gym environment with reset, step and task rewards.
5. Define parameter freezing and checkpoint loading for full or LoRA RL updates, reference-policy handling and normalization. Benchmark rollout latency and memory separately from imitation fine-tuning.
6. Validate outcomes on held-out scenes/tasks and record actual simulation timing. A dependency installation is not evidence of TGRPO correctness or benchmark reproduction.

There is deliberately no `train_tgrpo.py` that pretends to make these research integration choices automatically. This release fulfills the prerequisite/build environment scope; pi0.5 TGRPO algorithm integration remains separate work.
