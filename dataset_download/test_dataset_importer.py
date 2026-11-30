import unittest
from pathlib import Path
from unittest.mock import patch

from dataset_download.dataset_importer import DatasetImporter


class DatasetImporterTests(unittest.TestCase):
    @patch("dataset_download.dataset_importer.snapshot_download")
    def test_uavflow_downloads_parquet_snapshot(self, download):
        download.return_value = "output"
        importer = DatasetImporter("UAV-Flow")

        self.assertEqual(importer.downloadDataset("output"), Path("output"))
        download.assert_called_once_with(
            repo_id="wangxiangyu0814/UAV-Flow",
            repo_type="dataset",
            revision="262d4cfa1ae05d578204583414c085c88ef2cfe7",
            allow_patterns=["*.parquet"],
            local_dir="output",
        )

    @patch("dataset_download.dataset_importer.hf_hub_download")
    def test_indoor_uav_downloads_only_vla_archive(self, download):
        download.return_value = "output/vla_ins.zip"
        importer = DatasetImporter("Indoor UAV")

        self.assertEqual(importer.downloadDataset("output"), Path("output/vla_ins.zip"))
        download.assert_called_once_with(
            repo_id="ml-resources/Indoor_UAV",
            repo_type="dataset",
            filename="vla_ins.zip",
            revision="a567c4e45de779e2650e005217aa363c1f4117f4",
            local_dir="output",
        )

    def test_unknown_dataset_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown dataset"):
            DatasetImporter("not-a-dataset")

    def test_unimplemented_operations_raise(self):
        with self.assertRaises(NotImplementedError):
            DatasetImporter("Clover4").downloadDataset("output")
        with self.assertRaises(NotImplementedError):
            DatasetImporter("UAVFlow").convertToLeRobot()

    @patch("dataset_download.dataset_importer.snapshot_download", side_effect=OSError("download failed"))
    def test_download_errors_propagate(self, download):
        with self.assertRaisesRegex(OSError, "download failed"):
            DatasetImporter("uavflow").downloadDataset("output")


if __name__ == "__main__":
    unittest.main()
