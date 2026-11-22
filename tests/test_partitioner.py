"""Unit tests for car head unit partitioning service."""

import pytest
from magikolist.db.models import Track
from magikolist.services.partitioner import CarPartitionerService
from magikolist.repositories.sqlite import SQLiteTrackRepository
from magikolist.db.database import DatabaseManager


def generate_sample_tracks(count: int = 2842) -> list[Track]:
    return [
        Track(
            video_id=f"vid_{i:04d}",
            set_video_id=f"set_{i:04d}",
            title=f"Track {i}",
            artists=["Artist"],
            duration_seconds=180,
            original_position=i,
        )
        for i in range(count)
    ]


def test_disjoint_blocks_partitioning():
    """Verifies 2,842 songs divided into blocks of 150 produce exact counts with zero overlap."""
    tracks = generate_sample_tracks(2842)
    track_repo = SQLiteTrackRepository(DatabaseManager())
    partitioner = CarPartitionerService(track_repo)

    blocks = partitioner.generate_disjoint_blocks(tracks, block_size=150)

    # 2842 / 150 = 18 full blocks of 150, plus 1 block of 142 = 19 blocks total
    assert len(blocks) == 19
    assert blocks[0].track_count == 150
    assert blocks[-1].track_count == 142

    # Check that all 2,842 tracks are present with 0 duplicates
    collected_ids = []
    for b in blocks:
        for t in b.tracks:
            collected_ids.append(t.video_id)

    assert len(collected_ids) == 2842
    assert len(set(collected_ids)) == 2842  # No duplicates across blocks


def test_custom_block_size():
    """Verifies different block sizes (e.g. 100)."""
    tracks = generate_sample_tracks(550)
    track_repo = SQLiteTrackRepository(DatabaseManager())
    partitioner = CarPartitionerService(track_repo)

    blocks = partitioner.generate_disjoint_blocks(tracks, block_size=100)
    assert len(blocks) == 6
    assert blocks[0].track_count == 100
    assert blocks[-1].track_count == 50
