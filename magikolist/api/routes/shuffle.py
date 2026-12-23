"""Shuffling API routes."""

import time
from typing import Any
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from magikolist.db.models import ShuffleRequest, BackupSnapshot, Track
from magikolist.repositories.base import IPlaylistRepository, ITrackRepository, IBackupRepository
from magikolist.repositories.sqlite import (
    SQLitePlaylistRepository,
    SQLiteTrackRepository,
    SQLiteBackupRepository,
)
from magikolist.services.shuffler import ShuffleService, FisherYatesShuffleStrategy

router = APIRouter(prefix="/api/shuffle", tags=["shuffle"])

# Ephemeral in-memory progress state for active shuffle / rollback operations
_SHUFFLE_PROGRESS: dict[str, dict[str, Any]] = {}


def _make_progress_callback(clean_id: str, total_tracks: int):
    start_ts = time.time()
    initial = {
        "active": True,
        "completed": 0,
        "total": total_tracks,
        "percent": 0,
        "current_track": "Starting Fisher-Yates shuffle...",
        "eta_seconds": None,
    }
    _SHUFFLE_PROGRESS[clean_id] = initial
    _SHUFFLE_PROGRESS["latest"] = initial

    def _on_progress(completed: int, total: int, current_track: str = "") -> None:
        elapsed = max(0.05, time.time() - start_ts)
        rate = elapsed / max(1, completed)
        eta = max(0, int(round(rate * max(0, total - completed))))
        pct = min(100, int(round((completed / max(1, total)) * 100)))
        state = {
            "active": completed < total,
            "completed": completed,
            "total": total,
            "percent": pct,
            "current_track": current_track,
            "eta_seconds": eta,
        }
        _SHUFFLE_PROGRESS[clean_id] = state
        _SHUFFLE_PROGRESS["latest"] = state

    return _on_progress


def get_shuffle_service():
    backup_repo = SQLiteBackupRepository()
    track_repo = SQLiteTrackRepository()
    return ShuffleService(backup_repo, track_repo, FisherYatesShuffleStrategy())


class ShuffleResponse(BaseModel):
    status: str
    track_count: int
    mode: str
    mirror_playlist_id: str | None = None
    snapshot_id: str | None = None
    moved_video_ids: list[str] = []


class RollbackRequest(BaseModel):
    snapshot_id: str
    oauth_token: dict | None = None


@router.post("", response_model=ShuffleResponse)
def execute_shuffle(
    req: ShuffleRequest,
    service: ShuffleService = Depends(get_shuffle_service),
    playlist_repo: IPlaylistRepository = Depends(lambda: SQLitePlaylistRepository()),
    track_repo: ITrackRepository = Depends(lambda: SQLiteTrackRepository()),
):
    """Executes true shuffle with automated safety backup."""
    tracks = req.tracks
    playlist_title = req.playlist_title or "Playlist"

    if not tracks:
        playlist = playlist_repo.get_playlist(req.playlist_id)
        if not playlist or not playlist.tracks:
            # Fetch in-memory; only write to SQLite if persist_to_server=True
            from magikolist.yt.adapter import YouTubeMusicAdapter
            playlist = YouTubeMusicAdapter.fetch_playlist(req.playlist_id, oauth_credentials=req.oauth_token)
            if req.persist_to_server:
                playlist_repo.save_playlist(playlist)
                track_repo.save_tracks(playlist.playlist_id, playlist.tracks)
        tracks = playlist.tracks
        playlist_title = playlist.title

    effective_mode = "mirror" if req.playlist_id in ("LM", "LL") else req.mode
    custom_title = (req.mirror_title or "").strip()
    effective_mirror_title = custom_title or f"{playlist_title} (Shuffled)"

    clean_id = req.playlist_id.split("list=")[-1].split("&")[0]
    effective_total = min(req.max_moves, len(tracks)) if req.max_moves else len(tracks)
    progress_cb = _make_progress_callback(clean_id, effective_total)

    try:
        shuffled_tracks, mirror_id = service.execute_shuffle(
            playlist_id=req.playlist_id,
            playlist_title=playlist_title,
            tracks=tracks,
            mode=effective_mode,
            mirror_title=effective_mirror_title,
            oauth_token=req.oauth_token,
            progress_callback=progress_cb,
            persist_to_server=req.persist_to_server,
            max_moves=req.max_moves,
            seen_video_ids=req.seen_video_ids,
        )
        moved_ids = [t.video_id for t in shuffled_tracks]
        if req.persist_to_server and req.max_moves and moved_ids:
            track_repo.mark_tracks_in_rotation(clean_id, moved_ids)
        return ShuffleResponse(
            status="success",
            track_count=len(shuffled_tracks),
            mode=effective_mode,
            mirror_playlist_id=mirror_id,
            moved_video_ids=moved_ids,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Shuffle failed: {e}")
    finally:
        if clean_id in _SHUFFLE_PROGRESS:
            _SHUFFLE_PROGRESS[clean_id]["active"] = False


@router.get("/progress/{playlist_id}")
def get_shuffle_progress(playlist_id: str):
    """Returns real-time track-by-track progress for an active shuffle or rollback."""
    clean_id = playlist_id.split("list=")[-1].split("&")[0]
    return (
        _SHUFFLE_PROGRESS.get(clean_id)
        or _SHUFFLE_PROGRESS.get("latest")
        or {
            "active": False,
            "completed": 0,
            "total": 0,
            "percent": 0,
            "current_track": "",
            "eta_seconds": None,
        }
    )


@router.get("/snapshots/{playlist_id}", response_model=list[BackupSnapshot])
def list_snapshots(
    playlist_id: str,
    backup_repo: IBackupRepository = Depends(lambda: SQLiteBackupRepository()),
):
    """Lists safety backup snapshots for a playlist."""
    return backup_repo.list_snapshots(playlist_id)


@router.post("/rollback")
def rollback_snapshot(
    req: RollbackRequest,
    service: ShuffleService = Depends(get_shuffle_service),
    backup_repo: IBackupRepository = Depends(lambda: SQLiteBackupRepository()),
):
    """Restores playlist to a previous snapshot."""
    snap = backup_repo.get_snapshot(req.snapshot_id)
    clean_id = snap.playlist_id if snap else "latest"
    progress_cb = _make_progress_callback(clean_id, len(snap.tracks) if snap else 0)
    try:
        tracks = service.rollback_to_snapshot(
            snapshot_id=req.snapshot_id,
            oauth_token=req.oauth_token,
            progress_callback=progress_cb,
        )
        return {"status": "success", "restored_track_count": len(tracks)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Rollback failed: {e}")
    finally:
        if clean_id in _SHUFFLE_PROGRESS:
            _SHUFFLE_PROGRESS[clean_id]["active"] = False
