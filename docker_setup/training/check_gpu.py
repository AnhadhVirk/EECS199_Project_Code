import jax
import torch
print("JAX:", jax.__version__, jax.devices())
print("Torch:", torch.__version__, "CUDA:", torch.cuda.is_available())
assert any(d.platform == "gpu" for d in jax.devices()), "JAX GPU unavailable"
assert torch.cuda.is_available(), "Torch GPU unavailable"
print("OpenPI GPU prerequisite checks passed; no training or dataset validation performed.")
