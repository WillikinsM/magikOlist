"""Car Partitioning API routes."""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from magikolist.db.models import PartitionBlock, PartitionRequest, RollingCarRotation, RollingMixRequest
from magikolist.repositories.base import IPlaylistRepository, ITrackRepository
from magikolist.repositories.sqlite import SQLitePlaylistRepository, SQLiteTrackRepository
from magikolist.services.partitioner import CarPartitionerService

router = APIRouter(prefix="/api/blocks", tags=["blocks"])


def get_partitioner():
    return CarPartitionerService(SQLiteTrackRepository())


class PublishBlockRequest(BaseModel):
    block: PartitionBlock
    oauth_token: dict | None = None
    privacy: str = "PRIVATE"


@router.post("/partition", response_model=list[PartitionBlock])
def generate_blocks(
    req: PartitionRequest,
    partitioner: CarPartitionerService = Depends(get_partitioner),
    playlist_repo: IPlaylistRepository = Depends(lambda: SQLitePlaylistRepository()),
):
    """Partitions tracks into bite-sized car offline blocks (stateless when client passes tracks)."""
    tracks = req.tracks
    playlist_title = req.playlist_title or "Music"

    if not tracks:
        playlist = playlist_repo.get_playlist(req.playlist_id)
        if not playlist:
            raise HTTPException(status_code=404, detail="Playlist not found. Load playlist first.")
        tracks = playlist.tracks
        playlist_title = playlist.title

    template = req.naming_template
    if not template and req.naming_prefix:
        template = f"{req.naming_prefix} - Part {{n}} ({{start}}-{{end}})"

    blocks = partitioner.generate_disjoint_blocks(
        tracks=tracks,
        block_size=req.block_size,
        naming_template=template,
        playlist_name=playlist_title,
    )
    return blocks


@router.post("/publish")
def publish_block(
    req: PublishBlockRequest,
    partitioner: CarPartitionerService = Depends(get_partitioner),
):
    """Publishes a partitioned car block as a YouTube Music playlist."""
    try:
        yt_id = partitioner.publish_block_to_youtube(
            block=req.block,
            oauth_token=req.oauth_token,
            privacy=req.privacy,
        )
        return {"status": "published", "playlist_id": yt_id, "title": req.block.title}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to publish block: {e}")


@router.post("/rotation", response_model=RollingCarRotation)
def refresh_car_rotation(
    req: RollingMixRequest,
    partitioner: CarPartitionerService = Depends(get_partitioner),
):
    """Refreshes the dynamic rolling offline rotation with unplayed tracks (stateless when client passes tracks)."""
    try:
        rotation = partitioner.refresh_rolling_rotation(
            master_playlist_id=req.playlist_id,
            rotation_size=req.rotation_size,
            oauth_token=req.oauth_token,
            tracks=req.tracks,
            playlist_name=req.playlist_title,
            seen_video_ids=req.seen_video_ids,
            persist_history=req.persist_to_server,
        )
        return rotation
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to refresh offline rotation: {e}")
