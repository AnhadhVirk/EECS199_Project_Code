import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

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
            DatasetImporter("IndoorUAV").streamDataset()

    @patch("dataset_download.dataset_importer.snapshot_download", side_effect=OSError("download failed"))
    def test_download_errors_propagate(self, download):
        with self.assertRaisesRegex(OSError, "download failed"):
            DatasetImporter("uavflow").downloadDataset("output")

    @patch("dataset_download.dataset_importer.load_dataset")
    def test_stream_dataset_uavflow_from_hub(self, mock_load):
        """Test streaming UAVFlow dataset from HuggingFace Hub."""
        mock_ds = MagicMock()
        mock_ds.__iter__ = lambda self: iter([
            {"id": "1", "frame_idx": 0, "image": MagicMock(), "log": "{}"}
        ])
        mock_load.return_value = mock_ds
        
        importer = DatasetImporter("UAVFlow")
        rows = list(importer.streamDataset())
        
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "1")
        mock_load.assert_called_once()

    @patch("dataset_download.dataset_importer.load_dataset")
    def test_stream_dataset_uavflow_from_parquet_files(self, mock_load):
        """Test streaming UAVFlow from local parquet files."""
        mock_ds = MagicMock()
        mock_ds.__iter__ = lambda self: iter([])
        mock_load.return_value = mock_ds
        
        importer = DatasetImporter("UAVFlow")
        list(importer.streamDataset(parquetFiles=["local1.parquet", "local2.parquet"]))
        
        # Verify load_dataset was called with parquet data_files
        call_args = mock_load.call_args
        self.assertEqual(call_args[1]["data_files"], ["local1.parquet", "local2.parquet"])

    def test_stream_dataset_non_uavflow_raises(self):
        """Test that streaming non-UAVFlow datasets raises NotImplementedError."""
        with self.assertRaises(NotImplementedError):
            importer = DatasetImporter("IndoorUAV")
            list(importer.streamDataset())

    def test_convert_to_lerobot_non_uavflow_raises(self):
        """Test that converting non-UAVFlow datasets raises NotImplementedError."""
        with self.assertRaises(NotImplementedError):
            importer = DatasetImporter("IndoorUAV")
            importer.convertToLeRobot("/tmp/output")

    @patch("dataset_download.dataset_importer.DatasetImporter.streamDataset")
    def test_convert_to_lerobot_uavflow_requires_output_dir(self, mock_stream):
        """Test convertToLeRobot requires an output directory."""
        importer = DatasetImporter("UAVFlow")
        mock_stream.return_value = iter([])
        
        # Should not raise
        result = importer.convertToLeRobot("/tmp/output")
        self.assertIsInstance(result, dict)


if __name__ == "__main__":
    unittest.main()
