"""Domain models and DTO schemas for Magikolist."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class Track(BaseModel):
    """Represents a single track in a playlist."""

    video_id: str = Field(..., description="YouTube Video ID")
    title: str = Field(..., description="Song title")
    artists: list[str] = Field(default_factory=list, description="Artist names")
    album: str | None = Field(default=None, description="Album name")
    duration_seconds: int = Field(default=0, description="Duration in seconds")
    duration_text: str | None = Field(default=None, description="Human readable duration e.g. 3:45")
    set_video_id: str | None = Field(
        default=None,
        description="YouTube internal unique playlist item ID (required for reorder/move)",
    )
    thumbnail_url: str | None = None
    original_position: int = Field(default=0, description="0-indexed position in playlist")
    feedback_tokens: dict | None = None
    added_by: str | None = Field(default=None, description="Collaborator display name who added this track")
    added_by_id: str | None = Field(default=None, description="Collaborator channel ID if available")


class PlaylistSummary(BaseModel):
    """High-level summary of a playlist."""

    playlist_id: str
    title: str
    description: str | None = None
    track_count: int = 0
    privacy: Literal["PRIVATE", "PUBLIC", "UNLISTED"] = "PRIVATE"
    thumbnail_url: str | None = None
    author: str | None = None
    last_synced: datetime | None = None


class PlaylistDetail(PlaylistSummary):
    """Full detail of a playlist including track list."""

    tracks: list[Track] = Field(default_factory=list)


class PartitionBlock(BaseModel):
    """A sliced block of tracks tailored for offline car download."""

    block_index: int
    title: str
    track_count: int
    playlist_id: str | None = None  # YouTube Music playlist ID once published
    tracks: list[Track] = Field(default_factory=list)


class RollingCarRotation(BaseModel):
    """Dynamic offline rotation status."""

    playlist_id: str
    title: str = "[Offline] Active Rotation (150)"
    total_tracks: int = 150
    last_rotated: datetime | None = None
    unplayed_remaining: int = 0
    included_video_ids: list[str] = Field(default_factory=list)


class BackupSnapshot(BaseModel):
    """Immutable backup snapshot of a playlist before a shuffle or reorder."""

    snapshot_id: str
    playlist_id: str
    playlist_title: str
    created_at: datetime
    track_count: int
    tracks: list[Track]


# API Request / Response DTOs

class SyncPlaylistRequest(BaseModel):
    playlist_id: str = Field(..., min_length=5, description="YouTube playlist ID or URL")
    # In zero-knowledge mode, auth headers or tokens passed directly by client:
    oauth_token: dict | None = None
    # Zero-knowledge default: never persist playlist data to server SQLite unless user opted into 24/7 cloud sync
    persist_to_server: bool = False


class LibraryPlaylistsRequest(BaseModel):
    oauth_token: dict | None = None
    limit: int = Field(default=50, ge=1, le=200)


class ExtractByContributorRequest(BaseModel):
    playlist_id: str
    contributor: str = Field(..., min_length=1, max_length=200)
    tracks: list[Track]
    new_title: str | None = None
    privacy: str = "PRIVATE"
    oauth_token: dict | None = None


class ShuffleRequest(BaseModel):
    playlist_id: str
    mode: Literal["in_place", "mirror"] = "in_place"
    mirror_title: str | None = None
    oauth_token: dict | None = None
    persist_to_server: bool = False
    playlist_title: str | None = None
    tracks: list[Track] | None = None
    max_moves: int | None = Field(default=None, ge=10, le=5000)
    seen_video_ids: list[str] | None = None


class PartitionRequest(BaseModel):
    playlist_id: str
    block_size: int = Field(default=150, ge=25, le=500)
    naming_template: str = Field(default="[Car] {name} - Part {n} ({start}-{end})", description="Template with {n}, {start}, {end}, {name}")
    naming_prefix: str | None = None
    oauth_token: dict | None = None
    playlist_title: str | None = None
    tracks: list[Track] | None = None


class RollingMixRequest(BaseModel):
    playlist_id: str
    rotation_size: int = Field(default=150, ge=25, le=300)
    oauth_token: dict | None = None
    playlist_title: str | None = None
    tracks: list[Track] | None = None
    seen_video_ids: list[str] | None = None
    persist_to_server: bool = False


class AiCurateRequest(BaseModel):
    playlist_id: str
    prompt: str = Field(..., min_length=3, max_length=500, description="Natural language mood/vibe")
    target_count: int = Field(default=50, ge=10, le=200)
    playlist_title: str | None = None
    gemini_api_key: str | None = None  # BYOK (optional)
    oauth_token: dict | None = None
    tracks: list[Track] | None = None


class UserProfileSettings(BaseModel):
    """User profile settings."""

    user_id: str = "default"
    enable_cloud_automation: bool = False
    has_encrypted_oauth: bool = False
    has_gemini_key: bool = False
    gemini_key_masked: str | None = None
    preferred_block_size: int = 150
    target_playlist_id: str | None = None
    rotation_day: str = "sun"
    rotation_time: str = "03:00"
    automation_mode: Literal["in_place_top150", "offline_playlist"] = "in_place_top150"
