---
library_name: openpi
datasets:
- wangxiangyu0814/UAV-Flow
tags:
- robotics
- jax
---
# UAV-Flow π0.5

Full-parameter fine-tune initialized from the OpenPI π0.5 base checkpoint. This repository contains JAX/Orbax inference parameters and matching normalization assets. Training provenance and the action horizon are in run_config.json. This pipeline does not measure held-out performance.

With OpenPI revision 215abfb217dbac7d5f1273282331b9b1866c0479 installed, download this repository and run the following from its root:

```python
from pathlib import Path
import json
from train import config
from openpi.policies.policy_config import create_trained_policy
root = Path.cwd()
run = json.loads((root / "run_config.json").read_text())
policy = create_trained_policy(config(run["repo"], run["horizon"]), root)
```

Supply observation.images.front as an RGB uint8 HWC array, observation.state as four floats (initial-pose-relative x/y/z in metres and yaw in degrees), and prompt as an instruction. The actions in policy.infer(sample)["actions"] are successive current-yaw-frame dx/dy/dz in metres and wrapped yaw increments in radians at 5 Hz.
