"""AI Curation API routes."""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from magikolist.db.models import AiCurateRequest, Track
from magikolist.repositories.sqlite import SQLiteTrackRepository
from magikolist.services.curator import AiCuratorService

router = APIRouter(prefix="/api/curate", tags=["curation"])


class CurateResponse(BaseModel):
    status: str
    prompt: str
    track_count: int
    tracks: list[Track]
    created_playlist_id: str | None = None


@router.post("", response_model=CurateResponse)
def curate_playlist(req: AiCurateRequest):
    """Generates an AI-curated playlist from natural language prompt."""
    service = AiCuratorService(SQLiteTrackRepository())
    try:
        tracks, yt_id = service.curate_playlist(
            playlist_id=req.playlist_id,
            prompt=req.prompt,
            target_count=req.target_count,
            custom_title=req.playlist_title,
            gemini_api_key=req.gemini_api_key,
            oauth_token=req.oauth_token,
            tracks=req.tracks,
        )
        return CurateResponse(
            status="success",
            prompt=req.prompt,
            track_count=len(tracks),
            tracks=tracks,
            created_playlist_id=yt_id,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI curation failed: {e}")
