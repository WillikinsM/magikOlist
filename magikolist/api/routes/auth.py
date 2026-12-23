"""Authentication & User Profile routes (Google Device Code & BYOK)."""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from magikolist.core.security import vault
from magikolist.db.models import UserProfileSettings
from magikolist.repositories.base import IUserProfileRepository
from magikolist.repositories.sqlite import SQLiteUserProfileRepository
from magikolist.yt.adapter import YouTubeMusicAdapter

router = APIRouter(prefix="/api/auth", tags=["auth"])


def get_profile_repo() -> IUserProfileRepository:
    return SQLiteUserProfileRepository()


class DeviceCodeResponse(BaseModel):
    device_code: str
    user_code: str
    verification_url: str
    expires_in: int
    interval: int


class PollTokenRequest(BaseModel):
    device_code: str


class SaveSettingsRequest(BaseModel):
    user_id: str = "default"
    enable_cloud_automation: bool
    gemini_api_key: str | None = None
    preferred_block_size: int = 150
    target_playlist_id: str | None = None
    oauth_token: dict | None = None
    rotation_day: str = "sun"
    rotation_time: str = "03:00"
    automation_mode: str = "in_place_top150"


@router.post("/device/code", response_model=DeviceCodeResponse)
def start_device_code():
    """Starts Google Device Code OAuth flow (TV-style code)."""
    try:
        data = YouTubeMusicAdapter.start_device_oauth()
        return DeviceCodeResponse(
            device_code=data["device_code"],
            user_code=data["user_code"],
            verification_url=data.get("verification_url", "https://www.google.com/device"),
            expires_in=data.get("expires_in", 1800),
            interval=data.get("interval", 5),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initiate device OAuth: {e}")


@router.post("/device/poll")
def poll_device_token(req: PollTokenRequest):
    """Polls Google to check if the user completed authorization on their phone/browser."""
    try:
        data = YouTubeMusicAdapter.poll_device_token(req.device_code)
        if "error" in data:
            return {"status": "pending", "error": data["error"]}
        return {"status": "success", "token": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to poll device token: {e}")


@router.get("/profile/{user_id}", response_model=UserProfileSettings)
def get_user_profile(user_id: str = "default", repo: IUserProfileRepository = Depends(get_profile_repo)):
    """Returns current user profile and masked BYOK key."""
    return repo.get_profile(user_id)


@router.post("/profile")
def save_user_profile(req: SaveSettingsRequest, repo: IUserProfileRepository = Depends(get_profile_repo)):
    """Saves user profile settings with optional AES-256 encrypted BYOK keys for cloud sync."""
    valid_mode = req.automation_mode if req.automation_mode in ("in_place_top150", "offline_playlist") else "in_place_top150"
    profile = UserProfileSettings(
        user_id=req.user_id,
        enable_cloud_automation=req.enable_cloud_automation,
        preferred_block_size=req.preferred_block_size,
        target_playlist_id=req.target_playlist_id,
        rotation_day=req.rotation_day,
        rotation_time=req.rotation_time,
        automation_mode=valid_mode,  # type: ignore[arg-type]
    )

    encrypted_oauth = None
    encrypted_gemini = None

    if req.enable_cloud_automation:
        if req.oauth_token:
            import json
            encrypted_oauth = vault.encrypt(json.dumps(req.oauth_token), user_salt=req.user_id)
        if req.gemini_api_key:
            encrypted_gemini = vault.encrypt(req.gemini_api_key, user_salt=req.user_id)

    repo.save_profile(profile, encrypted_oauth=encrypted_oauth, encrypted_gemini=encrypted_gemini)

    try:
        from magikolist.api.main import reschedule_automation_job
        reschedule_automation_job(req.rotation_day, req.rotation_time)
    except Exception:
        pass

    return {
        "status": "saved",
        "cloud_automation": req.enable_cloud_automation,
        "server_keys_deleted": not req.enable_cloud_automation,
        "rotation_day": req.rotation_day,
        "rotation_time": req.rotation_time,
    }
