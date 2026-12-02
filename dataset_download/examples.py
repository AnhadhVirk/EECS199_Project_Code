#!/usr/bin/env python3
"""
Example usage of the enhanced DatasetImporter for UAVFlow streaming and LeRobot conversion.
"""

from pathlib import Path
from dataset_importer import DatasetImporter


def example_1_stream_and_convert():
    """Example 1: Stream UAVFlow from Hub and convert to LeRobot format."""
    print("=" * 60)
    print("Example 1: Stream from Hub and Convert")
    print("=" * 60)
    
    # Initialize importer for UAVFlow
    importer = DatasetImporter("UAVFlow")
    
    # Convert to LeRobot format with streaming
    report = importer.convertToLeRobot(
        outputDir="/tmp/uavflow_lerobot",
        sourceFrame="enu-ccw",
        maxEpisodes=10,  # Convert only first 10 for testing
        fps=5,
        instructionKey="instruction_unified"
    )
    
    # Print conversion summary
    print(f"\nConversion Report:")
    print(f"  Converted: {len(report['converted'])} episodes")
    print(f"  Already Present: {len(report['already_present'])} episodes")
    print(f"  Incomplete: {len(report['incomplete'])} episodes")
    
    if report['converted']:
        print(f"\nSample converted episode:")
        first = report['converted'][0]
        print(f"  ID: {first['id']}")
        print(f"  Frames: {first['frames']}")
        print(f"  Path: {first['path']}")


def example_2_stream_local_parquet():
    """Example 2: Stream from local parquet files."""
    print("\n" + "=" * 60)
    print("Example 2: Stream from Local Parquet Files")
    print("=" * 60)
    
    # Initialize importer
    importer = DatasetImporter("UAVFlow")
    
    # Convert from local parquet files
    local_parquet_files = [
        "/path/to/data/shard_1.parquet",
        "/path/to/data/shard_2.parquet",
    ]
    
    report = importer.convertToLeRobot(
        outputDir="/tmp/uavflow_lerobot_local",
        sourceFrame="enu-ccw",
        maxEpisodes=0,  # Convert all
        fps=5,
        parquetFiles=local_parquet_files
    )
    
    print(f"Conversion complete: {len(report['converted'])} episodes")


def example_3_iterate_stream():
    """Example 3: Custom streaming iteration."""
    print("\n" + "=" * 60)
    print("Example 3: Custom Streaming Iteration")
    print("=" * 60)
    
    importer = DatasetImporter("UAVFlow")
    
    # Stream rows directly for custom processing
    row_count = 0
    episode_ids = set()
    
    for row in importer.streamDataset():
        row_count += 1
        episode_ids.add(str(row["id"]))
        
        if row_count >= 100:  # Sample first 100 rows
            break
        
        if row_count % 20 == 0:
            print(f"  Processed {row_count} rows, {len(episode_ids)} unique episodes")
    
    print(f"\nTotal rows in sample: {row_count}")
    print(f"Unique episodes: {len(episode_ids)}")


def example_4_coordinate_frames():
    """Example 4: Convert with different coordinate frame."""
    print("\n" + "=" * 60)
    print("Example 4: Different Coordinate Frame")
    print("=" * 60)
    
    importer = DatasetImporter("UAVFlow")
    
    # Convert using NEU-Compass frame
    report = importer.convertToLeRobot(
        outputDir="/tmp/uavflow_lerobot_neu",
        sourceFrame="neu-compass",  # North-East-Up with compass heading
        maxEpisodes=5,
        fps=5
    )
    
    print(f"Conversion with neu-compass frame complete: {len(report['converted'])} episodes")
    if report['converted']:
        print(f"Provenance source_frame: {report['source_frame']}")


def example_5_different_fps():
    """Example 5: Resample to different frame rates."""
    print("\n" + "=" * 60)
    print("Example 5: Different Sampling Rates")
    print("=" * 60)
    
    importer = DatasetImporter("UAVFlow")
    
    for fps in [1, 2, 5]:
        report = importer.convertToLeRobot(
            outputDir=f"/tmp/uavflow_lerobot_{fps}hz",
            sourceFrame="enu-ccw",
            maxEpisodes=3,
            fps=fps
        )
        
        if report['converted']:
            avg_frames = sum(ep['frames'] for ep in report['converted']) / len(report['converted'])
            print(f"  {fps} Hz: Converted {len(report['converted'])} episodes, avg {avg_frames:.1f} frames")


if __name__ == "__main__":
    print("DatasetImporter - UAVFlow LeRobot Conversion Examples\n")
    
    # Note: These examples require:
    # - Internet connection for Hub streaming
    # - Sufficient disk space for output
    # - Required dependencies installed
    
    # Uncomment examples to run:
    
    # example_1_stream_and_convert()
    # example_2_stream_local_parquet()
    # example_3_iterate_stream()
    # example_4_coordinate_frames()
    # example_5_different_fps()
    
    print("\n" + "=" * 60)
    print("Examples ready to run - uncomment in main block to execute")
    print("=" * 60)
