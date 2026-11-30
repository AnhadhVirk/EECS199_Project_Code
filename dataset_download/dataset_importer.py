"""Download the source data used by the UAV dataset pipeline."""

from enum import Enum
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download


class DatasetImporter:
    class _Dataset(Enum):
        UAVFLOW = "uavflow"
        INDOOR_UAV = "indooruav"
        CLOVER4 = "clover4"

    def __init__(self, datasetName: str):
        normalizedName = datasetName.lower().replace(" ", "").replace("-", "").replace("_", "")
        try:
            self._dataset = self._Dataset(normalizedName)
        except ValueError as error:
            raise ValueError(
                f"Unknown dataset {datasetName!r}; choose UAVFlow, Indoor UAV, or Clover4"
            ) from error

    def downloadDataset(self, outputDir: str | Path) -> Path:
        """Download source files to outputDir and return their path."""
        if self._dataset == self._Dataset.CLOVER4:
            raise NotImplementedError("Clover4 downloading is not implemented")
        if self._dataset == self._Dataset.INDOOR_UAV:
            return Path(
                hf_hub_download(
                    repo_id="ml-resources/Indoor_UAV",
                    repo_type="dataset",
                    filename="vla_ins.zip",
                    revision="a567c4e45de779e2650e005217aa363c1f4117f4",
                    local_dir=outputDir,
                )
            )
        if self._dataset == self._Dataset.UAVFLOW:  # Explicitly check for UAVFlow
            return Path(
                snapshot_download(
                    repo_id="wangxiangyu0814/UAV-Flow",
                    repo_type="dataset",
                    revision="262d4cfa1ae05d578204583414c085c88ef2cfe7",
                    allow_patterns=["*.parquet"],
                    local_dir=outputDir,
                )
            )
        
        raise ValueError(f"Unhandled dataset {self._dataset}")

    def convertToLeRobot(self) -> None:
        """Convert the downloaded dataset to LeRobot format in a future implementation."""
        raise NotImplementedError("LeRobot conversion is not implemented")
