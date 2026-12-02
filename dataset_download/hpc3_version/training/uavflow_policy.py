"""Input adapter and sample check for the kit's pinned OpenPI JAX trainer."""
import sys

import numpy as np


class UAVFlowInputs:
    def __call__(self, data):
        rgb = np.asarray(data["observation.images.front"])
        if rgb.ndim != 3:
            raise ValueError(f"expected a single RGB frame, got {rgb.shape}")
        if rgb.shape[0] == 3:
            rgb = np.moveaxis(rgb, 0, -1)
        if rgb.shape[-1] != 3:
            raise ValueError(f"expected 3 channels, got {rgb.shape}")
        if np.issubdtype(rgb.dtype, np.floating):
            rgb = np.rint(np.clip(rgb, 0, 1) * 255).astype(np.uint8)
        blank = np.zeros_like(rgb)
        sample = {
            "state": np.asarray(data["observation.state"], dtype=np.float32),
            "image": {"base_0_rgb": rgb, "left_wrist_0_rgb": blank, "right_wrist_0_rgb": blank},
            "image_mask": {"base_0_rgb": np.True_, "left_wrist_0_rgb": np.False_, "right_wrist_0_rgb": np.False_},
            "prompt": data["prompt"],
        }
        if "action" in data:
            sample["actions"] = np.asarray(data["action"], dtype=np.float32)
        return sample


class UAVFlowOutputs:
    def __call__(self, data):
        return {"actions": np.asarray(data["actions"])[..., :4]}


def data_transforms(model_config):
    from openpi import transforms

    return transforms.Group(inputs=[UAVFlowInputs()], outputs=[UAVFlowOutputs()])


if __name__ == "__main__":
    from lerobot.common.datasets.lerobot_dataset import LeRobotDataset

    repo = sys.argv[1] if len(sys.argv) > 1 else "local/uavflow"
    ds = LeRobotDataset(repo, delta_timestamps={"action": [i / 5 for i in range(10)]})
    row = ds[0]
    sample = UAVFlowInputs()({**row, "prompt": ds.meta.tasks[int(row["task_index"])]})
    assert sample["actions"].shape == (10, 4) and sample["state"].shape == (4,)
    print("Frames:", len(ds), "episodes:", ds.meta.total_episodes, "prompt:", sample["prompt"])
    print("Front image:", sample["image"]["base_0_rgb"].shape, "action chunk:", sample["actions"].shape)
