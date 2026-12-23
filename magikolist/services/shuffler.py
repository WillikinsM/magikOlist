"""Shuffling service with unbiased Fisher-Yates, artist-spacing, and snapshot backups."""

import random
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from magikolist.core.monitoring import logger, SHUFFLES_TOTAL
from magikolist.db.models import Track, BackupSnapshot
from magikolist.repositories.base import IBackupRepository, ITrackRepository
from magikolist.yt.adapter import YouTubeMusicAdapter


class IShuffleStrategy(ABC):
    @abstractmethod
    def shuffle(self, tracks: list[Track]) -> list[Track]:
        pass


class FisherYatesShuffleStrategy(IShuffleStrategy):
    """Cryptographically sound, unbiased Fisher-Yates shuffle."""

    def shuffle(self, tracks: list[Track]) -> list[Track]:
        shuffled = tracks.copy()
        # Secure system random for true uniform distribution
        rng = random.SystemRandom()
        n = len(shuffled)
        for i in range(n - 1, 0, -1):
            j = rng.randint(0, i)
            shuffled[i], shuffled[j] = shuffled[j], shuffled[i]
        return shuffled


class BalancedArtistShuffleStrategy(IShuffleStrategy):
    """Shuffles tracks while spacing out consecutive tracks by the same artist."""

    def shuffle(self, tracks: list[Track]) -> list[Track]:
        base_shuffled = FisherYatesShuffleStrategy().shuffle(tracks)
        if len(base_shuffled) < 3:
            return base_shuffled

        result: list[Track] = [base_shuffled[0]]
        remaining = base_shuffled[1:]

        for _ in range(len(remaining)):
            last_artist = result[-1].artists[0] if result[-1].artists else None
            # Find candidate track whose artist doesn't match the immediate previous track
            candidate_idx = None
            for idx, candidate in enumerate(remaining):
                cand_artist = candidate.artists[0] if candidate.artists else None
                if cand_artist != last_artist:
                    candidate_idx = idx
                    break

            if candidate_idx is not None:
                result.append(remaining.pop(candidate_idx))
            else:
                # If no non-matching artist available, append next available
                result.append(remaining.pop(0))

        return result


class ShuffleService:
    """Orchestrates playlist shuffling, safety backups, and YouTube updates."""

    def __init__(
        self,
        backup_repo: IBackupRepository,
        track_repo: ITrackRepository,
        default_strategy: IShuffleStrategy | None = None,
    ):
        self.backup_repo = backup_repo
        self.track_repo = track_repo
        self.strategy = default_strategy or FisherYatesShuffleStrategy()

    def create_safety_backup(self, playlist_id: str, playlist_title: str, tracks: list[Track]) -> BackupSnapshot:
        """Creates an immutable snapshot backup before any shuffle or reorder."""
        snapshot_id = f"snap_{uuid.uuid4().hex[:12]}_{int(datetime.utcnow().timestamp())}"
        snapshot = BackupSnapshot(
            snapshot_id=snapshot_id,
            playlist_id=playlist_id,
            playlist_title=playlist_title,
            created_at=datetime.utcnow(),
            track_count=len(tracks),
            tracks=tracks,
        )
        self.backup_repo.create_snapshot(snapshot)
        logger.info(
            "Created safety backup snapshot before shuffle",
            snapshot_id=snapshot_id,
            playlist_id=playlist_id,
            track_count=len(tracks),
        )
        return snapshot

    def execute_shuffle(
        self,
        playlist_id: str,
        playlist_title: str,
        tracks: list[Track],
        mode: str = "in_place",
        mirror_title: str | None = None,
        oauth_token: dict | str | None = None,
        progress_callback=None,
        persist_to_server: bool = False,
        max_moves: int | None = None,
        seen_video_ids: list[str] | None = None,
    ) -> tuple[list[Track], str | None]:
        """
        Executes unbiased Fisher-Yates true shuffle:
        - When `max_moves` is set (e.g. 150 on a 1,200+ playlist), picks fresh unplayed
          tracks uniformly from across the entire library and moves/copies those top N tracks
          so daily YouTube Data API v3 quota is never exceeded.
        Returns: (affected_tracks, mirror_playlist_id_if_created)
        """
        if seen_video_ids and max_moves and max_moves < len(tracks):
            seen_set = set(seen_video_ids)
            unplayed = [t for t in tracks if t.video_id not in seen_set]
            already_seen = [t for t in tracks if t.video_id in seen_set]
            shuffled = self.strategy.shuffle(unplayed) + self.strategy.shuffle(already_seen)
        else:
            shuffled = self.strategy.shuffle(tracks)

        effective_count = min(max_moves, len(shuffled)) if max_moves else len(shuffled)
        target_slice = shuffled[:effective_count]

        created_mirror_id = None
        try:
            if mode == "mirror":
                title = mirror_title or f"{playlist_title} (Shuffled)"
                desc = f"magikOlist True Shuffle copy of {playlist_title} ({len(target_slice)} tracks)"
                video_ids = [t.video_id for t in target_slice]
                track_titles = [t.title for t in target_slice]
                created_mirror_id = YouTubeMusicAdapter.create_playlist_with_tracks(
                    title=title,
                    description=desc,
                    video_ids=video_ids,
                    oauth_credentials=oauth_token,
                    progress_callback=progress_callback,
                    track_titles=track_titles,
                )
            else:
                YouTubeMusicAdapter.reorder_playlist_in_place(
                    playlist_id=playlist_id,
                    desired_track_order=target_slice,
                    oauth_credentials=oauth_token,
                    progress_callback=progress_callback,
                )

            if persist_to_server:
                self.track_repo.save_tracks(playlist_id, shuffled)
            SHUFFLES_TOTAL.labels(status="success", mode=mode).inc()
            return target_slice, created_mirror_id

        except Exception as e:
            SHUFFLES_TOTAL.labels(status="error", mode=mode).inc()
            logger.error("Failed to execute shuffle", error=str(e), playlist_id=playlist_id)
            raise

    def rollback_to_snapshot(
        self,
        snapshot_id: str,
        oauth_token: dict | str | None = None,
        progress_callback=None,
    ) -> list[Track]:
        """Restores a playlist to an exact previous snapshot order."""
        snapshot = self.backup_repo.get_snapshot(snapshot_id)
        if not snapshot:
            raise ValueError(f"Snapshot {snapshot_id} not found")

        logger.info(
            "Rolling back playlist to snapshot",
            snapshot_id=snapshot_id,
            playlist_id=snapshot.playlist_id,
        )
        YouTubeMusicAdapter.reorder_playlist_in_place(
            playlist_id=snapshot.playlist_id,
            desired_track_order=snapshot.tracks,
            oauth_credentials=oauth_token,
            progress_callback=progress_callback,
        )
        return snapshot.tracks
