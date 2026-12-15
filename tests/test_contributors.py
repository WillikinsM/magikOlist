"""Unit tests for collaborative contributor parsing, quota detection, and zero-knowledge rotation."""

from unittest.mock import patch, MagicMock
import httpx
from magikolist.db.models import Track
from magikolist.services.partitioner import CarPartitionerService
from magikolist.yt.adapter import YouTubeMusicAdapter


def test_extract_contributors_from_items():
    items = [
        {
            "playlistVideoRenderer": {
                "videoId": "vid_1",
                "contributor": {
                    "name": {"simpleText": "Wife"},
                    "endpoint": {"browseEndpoint": {"browseId": "UC_WIFE"}},
                },
            }
        },
        {
            "playlistVideoRenderer": {
                "videoId": "vid_2",
                "contributor": {
                    "name": {"runs": [{"text": "Willikins"}]},
                    "endpoint": {"browseEndpoint": {"browseId": "UC_WILL"}},
                },
            }
        },
        {
            "continuationItemRenderer": {
                "continuationEndpoint": {
                    "continuationCommand": {"token": "NEXT_PAGE_TOKEN"}
                }
            }
        },
    ]
    mapping = {}
    token = YouTubeMusicAdapter._extract_contributors_from_items(items, mapping)
    assert token == "NEXT_PAGE_TOKEN"
    assert mapping["vid_1"] == ("Wife", "UC_WIFE")
    assert mapping["vid_2"] == ("Willikins", "UC_WILL")


def test_quota_exceeded_not_retried():
    req = httpx.Request("POST", "https://www.googleapis.com/youtube/v3/playlistItems")
    resp = httpx.Response(
        403,
        request=req,
        text='{"error":{"code":403,"message":"The request cannot be completed because you have exceeded your quota.","errors":[{"reason":"quotaExceeded"}]}}',
    )
    exc = httpx.HTTPStatusError("403 Forbidden", request=req, response=resp)
    assert YouTubeMusicAdapter._is_quota_exceeded(exc) is True
    assert YouTubeMusicAdapter._is_rate_limit_or_transient(exc) is False


def test_zero_knowledge_rolling_rotation_avoids_seen_tracks():
    tracks = [Track(video_id=f"v{i}", title=f"Song {i}", artists=["Artist"]) for i in range(10)]
    mock_repo = MagicMock()
    service = CarPartitionerService(mock_repo)

    with patch.object(YouTubeMusicAdapter, "create_playlist_with_tracks", return_value="PL_NEW") as mock_create:
        result = service.refresh_rolling_rotation(
            master_playlist_id="PL_MASTER",
            rotation_size=4,
            oauth_token={"access_token": "tok"},
            tracks=tracks,
            playlist_name="Shared",
            seen_video_ids=["v0", "v1", "v2", "v3", "v4", "v5"],
            persist_history=False,
        )

    assert result.playlist_id == "PL_NEW"
    assert result.total_tracks == 4
    assert set(result.included_video_ids) == {"v6", "v7", "v8", "v9"}
    assert result.unplayed_remaining == 0
    mock_repo.mark_tracks_in_rotation.assert_not_called()
    mock_create.assert_called_once()
