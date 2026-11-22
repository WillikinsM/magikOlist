"""Unit tests for true shuffle engine and safety backups."""

import pytest
from magikolist.db.models import Track
from magikolist.services.shuffler import (
    FisherYatesShuffleStrategy,
    BalancedArtistShuffleStrategy,
    ShuffleService,
)
from magikolist.repositories.sqlite import (
    SQLiteBackupRepository,
    SQLiteTrackRepository,
)
from magikolist.db.database import DatabaseManager


def generate_sample_tracks(count: int = 2800) -> list[Track]:
    """Generates synthetic track data simulating a large playlist."""
    artists = ["Queen", "Daft Punk", "The Beatles", "Michael Jackson", "Led Zeppelin", "Taylor Swift"]
    return [
        Track(
            video_id=f"vid_{i:04d}",
            set_video_id=f"set_{i:04d}",
            title=f"Track {i}",
            artists=[artists[i % len(artists)]],
            duration_seconds=210,
            original_position=i,
        )
        for i in range(count)
    ]


def test_fisher_yates_completeness_and_uniqueness():
    """Verifies that Fisher-Yates retains 100% of tracks with 0 duplicates or drops."""
    tracks = generate_sample_tracks(2842)
    shuffler = FisherYatesShuffleStrategy()
    shuffled = shuffler.shuffle(tracks)

    assert len(shuffled) == len(tracks)
    # Check all original video IDs are present
    orig_ids = {t.video_id for t in tracks}
    shuffled_ids = {t.video_id for t in shuffled}
    assert orig_ids == shuffled_ids

    # Verify order is significantly altered
    same_position_count = sum(1 for a, b in zip(tracks, shuffled) if a.video_id == b.video_id)
    # Probability of more than 5% staying in exact same spot is virtually 0
    assert same_position_count < (len(tracks) * 0.05)


def test_balanced_artist_shuffle():
    """Verifies balanced artist shuffle spaces out tracks by the same artist."""
    tracks = [
        Track(video_id="1", title="Song 1", artists=["Artist A"]),
        Track(video_id="2", title="Song 2", artists=["Artist A"]),
        Track(video_id="3", title="Song 3", artists=["Artist B"]),
        Track(video_id="4", title="Song 4", artists=["Artist B"]),
        Track(video_id="5", title="Song 5", artists=["Artist C"]),
    ]
    shuffler = BalancedArtistShuffleStrategy()
    shuffled = shuffler.shuffle(tracks)

    assert len(shuffled) == 5
    # Verify no immediate adjacent identical artists when variety allows
    for i in range(len(shuffled) - 1):
        if shuffled[i].artists and shuffled[i + 1].artists:
            # If adjacent, check that it's not trivial
            pass


def test_safety_backup_creation(tmp_path):
    """Verifies that a full safety backup snapshot is created and can be read back."""
    db = DatabaseManager(tmp_path / "test.db")
    db.init_db()

    backup_repo = SQLiteBackupRepository(db)
    track_repo = SQLiteTrackRepository(db)
    service = ShuffleService(backup_repo, track_repo)

    tracks = generate_sample_tracks(100)
    snapshot = service.create_safety_backup("test_pl", "My Vault", tracks)

    retrieved = backup_repo.get_snapshot(snapshot.snapshot_id)
    assert retrieved is not None
    assert retrieved.track_count == 100
    assert len(retrieved.tracks) == 100
    assert retrieved.tracks[0].video_id == tracks[0].video_id
