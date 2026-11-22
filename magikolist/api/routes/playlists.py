"""Playlists API routes."""

from fastapi import APIRouter, HTTPException, Depends
from magikolist.db.models import PlaylistDetail, PlaylistSummary, SyncPlaylistRequest, LibraryPlaylistsRequest
from magikolist.repositories.base import IPlaylistRepository, ITrackRepository
from magikolist.repositories.sqlite import SQLitePlaylistRepository, SQLiteTrackRepository
from magikolist.yt.adapter import YouTubeMusicAdapter

router = APIRouter(prefix="/api/playlists", tags=["playlists"])


def get_repos():
    return SQLitePlaylistRepository(), SQLiteTrackRepository()


@router.post("/sync", response_model=PlaylistDetail)
def sync_playlist(req: SyncPlaylistRequest, repos=Depends(get_repos)):
    """Fetches full playlist from YouTube Music. Zero-knowledge by default: writes to SQLite only when persist_to_server=True."""
    playlist_repo, track_repo = repos
    try:
        detail = YouTubeMusicAdapter.fetch_playlist(
            playlist_id=req.playlist_id,
            oauth_credentials=req.oauth_token,
        )
        if req.persist_to_server:
            playlist_repo.save_playlist(detail)
            track_repo.save_tracks(detail.playlist_id, detail.tracks)
        return detail
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to sync playlist: {e}")


@router.post("/library", response_model=list[PlaylistSummary])
def list_library_playlists(req: LibraryPlaylistsRequest):
    """Fetches playlists saved in the user's YouTube Music account (stateless, zero server persistence)."""
    if not req.oauth_token:
        return []
    try:
        return YouTubeMusicAdapter.fetch_library_playlists(
            oauth_credentials=req.oauth_token,
            limit=req.limit,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load account playlists: {e}")


@router.get("", response_model=list[PlaylistSummary])
def list_playlists(playlist_repo: IPlaylistRepository = Depends(lambda: SQLitePlaylistRepository())):
    """Lists locally cached playlists."""
    return playlist_repo.list_playlists()


@router.get("/{playlist_id}", response_model=PlaylistDetail)
def get_playlist(playlist_id: str, playlist_repo: IPlaylistRepository = Depends(lambda: SQLitePlaylistRepository())):
    """Retrieves full playlist with tracks."""
    playlist = playlist_repo.get_playlist(playlist_id)
    if not playlist:
        raise HTTPException(status_code=404, detail="Playlist not found in local cache")
    return playlist
