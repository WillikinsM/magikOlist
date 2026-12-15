"""YouTube Music & YouTube Data API v3 Adapter with pagination, batching, polite pacing, and OAuth."""

import json
import random
import re
import time
from typing import Any, Callable, TypeVar
import httpx
from ytmusicapi import YTMusic, OAuthCredentials

from magikolist.core.config import settings
from magikolist.core.monitoring import logger, TRACKS_SYNCED_TOTAL, SYNC_DURATION_SECONDS
from magikolist.db.models import PlaylistDetail, PlaylistSummary, Track

T = TypeVar("T")

YT_DATA_API_BASE = "https://www.googleapis.com/youtube/v3"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_DEVICE_CODE_URL = "https://oauth2.googleapis.com/device/code"


class YouTubeMusicAdapter:
    """Adapter decoupling YouTube Data API v3 & ytmusicapi operations from domain logic."""

    @staticmethod
    def _is_quota_exceeded(exc: Exception) -> bool:
        """Detects YouTube Data API v3 daily quota exhaustion (HTTP 403 quotaExceeded)."""
        if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
            body = exc.response.text.lower()
            if exc.response.status_code == 403 and ("quotaexceeded" in body or "quota" in body):
                return True
        msg = str(exc).lower()
        return "quotaexceeded" in msg or "daily quota exceeded" in msg

    @staticmethod
    def _is_rate_limit_or_transient(exc: Exception) -> bool:
        """Detects HTTP 409/429 rate limits or transient 5xx/network errors safe to retry."""
        if YouTubeMusicAdapter._is_quota_exceeded(exc):
            return False
        msg = str(exc).lower()
        transient_signals = (
            "409",
            "conflict",
            "429",
            "too many requests",
            "rate limit",
            "500",
            "502",
            "503",
            "504",
            "timed out",
            "timeout",
            "temporarily unavailable",
        )
        return any(sig in msg for sig in transient_signals)

    @staticmethod
    def _polite_delay(extra_pause: float = 0.0) -> None:
        """Adds jittered human-paced delay between YouTube write mutations."""
        low = max(0.0, settings.YT_MUTATION_DELAY_MIN_SEC)
        high = max(low, settings.YT_MUTATION_DELAY_MAX_SEC)
        time.sleep(random.uniform(low, high) + extra_pause)

    @classmethod
    def _execute_with_backoff(cls, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Executes a YouTube API call with exponential backoff + jitter on 429/transient errors."""
        max_retries = max(0, settings.YT_MAX_RETRIES)
        for attempt in range(max_retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                if attempt >= max_retries or not cls._is_rate_limit_or_transient(exc):
                    raise
                delay = settings.YT_BACKOFF_BASE_SEC * (2**attempt) + random.uniform(0.2, 1.0)
                logger.warning(
                    "Rate limit or transient YouTube error; backing off",
                    attempt=attempt + 1,
                    max_retries=max_retries,
                    backoff_seconds=round(delay, 2),
                    error=str(exc),
                )
                time.sleep(delay)
        raise RuntimeError("Unreachable retry loop exit")

    @classmethod
    def _parse_oauth_dict(cls, oauth_credentials: dict | str | None) -> dict[str, Any] | None:
        """Normalizes oauth_credentials into a dict if it contains OAuth token fields."""
        if not oauth_credentials:
            return None
        if isinstance(oauth_credentials, str):
            raw = oauth_credentials.strip()
            if raw.startswith("{"):
                try:
                    oauth_credentials = json.loads(raw)
                except Exception:
                    return None
            else:
                return None
        if isinstance(oauth_credentials, dict) and (
            "access_token" in oauth_credentials or "refresh_token" in oauth_credentials
        ):
            return dict(oauth_credentials)
        return None

    @classmethod
    def _get_valid_access_token(cls, oauth_credentials: dict | str | None) -> str | None:
        """
        Extracts a valid OAuth 2.0 Bearer access_token, automatically refreshing via
        Google's token endpoint if expired or if only a refresh_token is active.
        """
        token_dict = cls._parse_oauth_dict(oauth_credentials)
        if not token_dict:
            return None

        access_token = token_dict.get("access_token")
        refresh_token = token_dict.get("refresh_token")
        expires_at = int(token_dict.get("expires_at") or 0)
        now = int(time.time())

        # If expires_at was set and is still valid for >60s, use access_token directly
        if access_token and expires_at > now + 60:
            return access_token

        # If expires_at was not recorded on an older token, probe or refresh if we have refresh_token
        if refresh_token and settings.YTMUSIC_CLIENT_ID:
            try:
                resp = httpx.post(
                    GOOGLE_TOKEN_URL,
                    data={
                        "client_id": settings.YTMUSIC_CLIENT_ID,
                        "client_secret": settings.YTMUSIC_CLIENT_SECRET or "",
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    fresh = resp.json()
                    if fresh.get("access_token"):
                        return fresh["access_token"]
            except Exception as e:
                logger.warning("Token refresh attempt failed; falling back to existing access_token", error=str(e))

        return access_token

    @classmethod
    def get_client(cls, oauth_credentials: dict | str | None = None) -> YTMusic:
        """Initializes a YTMusic client from credentials (or unauthenticated fallback)."""
        if not oauth_credentials:
            return YTMusic()
        token_dict = cls._parse_oauth_dict(oauth_credentials)
        if token_dict and settings.YTMUSIC_CLIENT_ID:
            if not token_dict.get("expires_at"):
                token_dict["expires_at"] = int(time.time()) + int(token_dict.get("expires_in", 3600))
            app_oauth = OAuthCredentials(
                client_id=settings.YTMUSIC_CLIENT_ID,
                client_secret=settings.YTMUSIC_CLIENT_SECRET or "",
            )
            return YTMusic(auth=token_dict, oauth_credentials=app_oauth)
        if isinstance(oauth_credentials, dict):
            return YTMusic(auth=json.dumps(oauth_credentials))
        return YTMusic(auth=oauth_credentials)

    @classmethod
    def fetch_library_playlists(
        cls,
        oauth_credentials: dict | str | None,
        limit: int = 50,
    ) -> list[PlaylistSummary]:
        """
        Fetches playlists saved in the authenticated user's account (both public and private).
        Uses the official YouTube Data API v3 (`playlists?mine=true`) when an OAuth token is present.
        """
        if not oauth_credentials:
            return []

        access_token = cls._get_valid_access_token(oauth_credentials)
        if access_token:
            summaries: list[PlaylistSummary] = []
            seen_ids: set[str] = set()
            page_token: str | None = None
            headers = {"Authorization": f"Bearer {access_token}"}

            def _append_playlist_item(item: dict[str, Any]) -> None:
                pid = item.get("id")
                if not pid or pid in seen_ids:
                    return
                snippet = item.get("snippet", {})
                content_details = item.get("contentDetails", {})
                status_obj = item.get("status", {})
                privacy_raw = str(status_obj.get("privacyStatus", "private")).upper()
                privacy = privacy_raw if privacy_raw in ("PRIVATE", "PUBLIC", "UNLISTED") else "PRIVATE"
                thumbs = snippet.get("thumbnails", {})
                thumb_url = (
                    thumbs.get("high", {}).get("url")
                    or thumbs.get("medium", {}).get("url")
                    or thumbs.get("default", {}).get("url")
                )
                seen_ids.add(pid)
                summaries.append(
                    PlaylistSummary(
                        playlist_id=pid,
                        title=snippet.get("title") or "Untitled Playlist",
                        description=snippet.get("description") or "",
                        track_count=int(content_details.get("itemCount") or 0),
                        privacy=privacy,  # type: ignore[arg-type]
                        thumbnail_url=thumb_url,
                        author=snippet.get("channelTitle"),
                    )
                )

            while len(summaries) < limit:
                params: dict[str, Any] = {
                    "part": "snippet,contentDetails,status",
                    "mine": "true",
                    "maxResults": min(50, limit - len(summaries)),
                }
                if page_token:
                    params["pageToken"] = page_token

                resp = httpx.get(f"{YT_DATA_API_BASE}/playlists", headers=headers, params=params, timeout=15.0)
                if resp.status_code >= 400:
                    err_detail = resp.text
                    try:
                        err_detail = resp.json().get("error", {}).get("message", resp.text)
                    except Exception:
                        pass
                    logger.error("YouTube Data API v3 playlists.list failed", status=resp.status_code, detail=err_detail)
                    raise RuntimeError(f"YouTube API error ({resp.status_code}): {err_detail}")

                payload = resp.json()
                for item in payload.get("items", []):
                    _append_playlist_item(item)

                page_token = payload.get("nextPageToken")
                if not page_token:
                    break

            logger.info("Loaded account playlists via YouTube Data API v3", count=len(summaries))
            return summaries

        # Fallback for non-OAuth browser headers
        client = cls.get_client(oauth_credentials)
        raw_items = cls._execute_with_backoff(client.get_library_playlists, limit=limit)
        summaries = []
        for item in raw_items or []:
            pid = item.get("playlistId")
            if not pid or pid == "LM":
                continue
            raw_count = str(item.get("count") or "0")
            digits = re.sub(r"[^\d]", "", raw_count)
            thumbs = item.get("thumbnails") or []
            thumb_url = thumbs[-1].get("url") if thumbs and isinstance(thumbs[-1], dict) else None
            summaries.append(
                PlaylistSummary(
                    playlist_id=pid,
                    title=item.get("title") or "Untitled Playlist",
                    description=item.get("description"),
                    track_count=int(digits) if digits else 0,
                    thumbnail_url=thumb_url,
                )
            )
        return summaries

    @classmethod
    def _extract_contributors_from_items(
        cls,
        items: list[dict[str, Any]],
        mapping: dict[str, tuple[str, str | None]],
    ) -> str | None:
        """Parses playlistVideoRenderer.contributor and returns next continuation token if present."""
        next_token: str | None = None
        for entry in items:
            if not isinstance(entry, dict):
                continue
            renderer = entry.get("playlistVideoRenderer")
            if isinstance(renderer, dict):
                vid = renderer.get("videoId")
                contrib = renderer.get("contributor")
                if vid and isinstance(contrib, dict):
                    name_obj = contrib.get("name") or {}
                    name = name_obj.get("simpleText")
                    if not name and isinstance(name_obj.get("runs"), list):
                        name = "".join(r.get("text", "") for r in name_obj["runs"] if isinstance(r, dict))
                    browse_id = (
                        contrib.get("endpoint", {})
                        .get("browseEndpoint", {})
                        .get("browseId")
                    )
                    if name:
                        mapping[vid] = (name.strip(), browse_id)
            cont = entry.get("continuationItemRenderer")
            if isinstance(cont, dict):
                token = (
                    cont.get("continuationEndpoint", {})
                    .get("continuationCommand", {})
                    .get("token")
                )
                if token:
                    next_token = token
        return next_token

    @classmethod
    def _fetch_playlist_contributors(cls, clean_id: str, max_pages: int = 40) -> dict[str, tuple[str, str | None]]:
        """
        Best-effort lookup of per-track collaborators on collaborative YouTube playlists.
        YouTube Data API v3 omits `addedBy`, so this reads `playlistVideoRenderer.contributor`
        from the playlist's public web data (stopping after page 1 if not collaborative).
        """
        mapping: dict[str, tuple[str, str | None]] = {}
        try:
            web_headers = {
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                "Accept-Language": "en-US,en;q=0.9",
                "Cookie": "SOCS=CAI",
            }
            resp = httpx.get(
                f"https://www.youtube.com/playlist?list={clean_id}",
                headers=web_headers,
                timeout=10.0,
                follow_redirects=True,
            )
            if resp.status_code != 200:
                return mapping

            html = resp.text
            data_match = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html, re.DOTALL)
            if not data_match:
                data_match = re.search(r"ytInitialData\"\s*\]\s*=\s*(\{.*?\});</script>", html, re.DOTALL)
            if not data_match:
                return mapping

            initial_data = json.loads(data_match.group(1))
            api_key_match = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
            api_key = api_key_match.group(1) if api_key_match else None

            # Locate playlistVideoListRenderer.contents
            contents: list[dict[str, Any]] = []
            tabs = (
                initial_data.get("contents", {})
                .get("twoColumnBrowseResultsRenderer", {})
                .get("tabs", [])
            )
            for tab in tabs:
                sec_list = (
                    tab.get("tabRenderer", {})
                    .get("content", {})
                    .get("sectionListRenderer", {})
                    .get("contents", [])
                )
                for sec in sec_list:
                    items = (
                        sec.get("itemSectionRenderer", {})
                        .get("contents", [])
                    )
                    for it in items:
                        pl_list = it.get("playlistVideoListRenderer")
                        if isinstance(pl_list, dict):
                            contents = pl_list.get("contents", [])
                            break

            next_token = cls._extract_contributors_from_items(contents, mapping)
            # If page 1 has no contributor metadata, this is not a collaborative playlist
            if not mapping or not next_token or not api_key:
                return mapping

            for _ in range(max_pages - 1):
                if not next_token:
                    break
                cont_resp = httpx.post(
                    f"https://www.youtube.com/youtubei/v1/browse?key={api_key}",
                    headers={**web_headers, "Content-Type": "application/json"},
                    json={
                        "context": {
                            "client": {
                                "clientName": "WEB",
                                "clientVersion": "2.20240726.00.00",
                                "hl": "en",
                            }
                        },
                        "continuation": next_token,
                    },
                    timeout=10.0,
                )
                if cont_resp.status_code != 200:
                    break
                cont_data = cont_resp.json()
                actions = cont_data.get("onResponseReceivedActions", [])
                page_items: list[dict[str, Any]] = []
                for act in actions:
                    append_items = act.get("appendContinuationItemsAction", {}).get("continuationItems", [])
                    if append_items:
                        page_items.extend(append_items)
                if not page_items:
                    break
                next_token = cls._extract_contributors_from_items(page_items, mapping)
        except Exception as e:
            logger.warning("Contributor enrichment skipped", playlist_id=clean_id, error=str(e))
        return mapping

    @classmethod
    def _fetch_playlist_via_data_api(
        cls,
        clean_id: str,
        access_token: str,
        max_tracks: int | None = None,
    ) -> PlaylistDetail:
        """Fetches full playlist metadata and items (public or private) via official YouTube Data API v3."""
        headers = {"Authorization": f"Bearer {access_token}"}

        meta_resp = httpx.get(
            f"{YT_DATA_API_BASE}/playlists",
            headers=headers,
            params={"part": "snippet,contentDetails,status", "id": clean_id},
            timeout=15.0,
        )
        meta_resp.raise_for_status()
        meta_items = meta_resp.json().get("items", [])
        if not meta_items:
            raise ValueError(f"Playlist '{clean_id}' not found or not accessible by this account.")

        meta = meta_items[0]
        snippet = meta.get("snippet", {})
        status_obj = meta.get("status", {})
        privacy_raw = str(status_obj.get("privacyStatus", "private")).upper()
        privacy = privacy_raw if privacy_raw in ("PRIVATE", "PUBLIC", "UNLISTED") else "PRIVATE"
        thumbs = snippet.get("thumbnails", {})
        thumb_url = (
            thumbs.get("high", {}).get("url")
            or thumbs.get("medium", {}).get("url")
            or thumbs.get("default", {}).get("url")
        )

        tracks: list[Track] = []
        page_token: str | None = None
        playlist_owner_name = snippet.get("channelTitle") or None
        playlist_owner_id = snippet.get("channelId") or None
        contributor_map = cls._fetch_playlist_contributors(clean_id)

        while True:
            params: dict[str, Any] = {
                "part": "snippet,contentDetails,status",
                "playlistId": clean_id,
                "maxResults": 50,
            }
            if page_token:
                params["pageToken"] = page_token

            items_resp = httpx.get(
                f"{YT_DATA_API_BASE}/playlistItems",
                headers=headers,
                params=params,
                timeout=15.0,
            )
            items_resp.raise_for_status()
            payload = items_resp.json()

            for item in payload.get("items", []):
                item_snippet = item.get("snippet", {})
                resource = item_snippet.get("resourceId", {})
                vid = resource.get("videoId") or item.get("contentDetails", {}).get("videoId")
                if not vid:
                    continue

                item_title = item_snippet.get("title") or "Unknown Title"
                if item_title in ("Deleted video", "Private video"):
                    continue

                owner_channel = item_snippet.get("videoOwnerChannelTitle") or ""
                if owner_channel.endswith(" - Topic"):
                    owner_channel = owner_channel[: -len(" - Topic")]
                artists = [owner_channel] if owner_channel else ["Unknown Artist"]

                item_thumbs = item_snippet.get("thumbnails", {})
                item_thumb = (
                    item_thumbs.get("medium", {}).get("url")
                    or item_thumbs.get("default", {}).get("url")
                )

                contrib_info = contributor_map.get(vid)
                added_by_name = contrib_info[0] if contrib_info else playlist_owner_name
                added_by_id = contrib_info[1] if contrib_info else playlist_owner_id

                tracks.append(
                    Track(
                        video_id=vid,
                        title=item_title,
                        artists=artists,
                        album=None,
                        duration_seconds=210,  # Default ~3:30 estimate when Data API v3 playlistItems is used
                        duration_text="3:30",
                        set_video_id=item.get("id"),  # Official playlistItem ID for reordering
                        thumbnail_url=item_thumb,
                        original_position=len(tracks),
                        added_by=added_by_name,
                        added_by_id=added_by_id,
                    )
                )
                if max_tracks and len(tracks) >= max_tracks:
                    break

            if max_tracks and len(tracks) >= max_tracks:
                break
            page_token = payload.get("nextPageToken")
            if not page_token:
                break

        return PlaylistDetail(
            playlist_id=clean_id,
            title=snippet.get("title") or "Untitled Playlist",
            description=snippet.get("description") or "",
            track_count=len(tracks),
            privacy=privacy,  # type: ignore[arg-type]
            thumbnail_url=thumb_url,
            tracks=tracks,
        )

    @classmethod
    def fetch_playlist(
        cls,
        playlist_id: str,
        oauth_credentials: dict | str | None = None,
        max_tracks: int | None = None,
    ) -> PlaylistDetail:
        """Fetches complete playlist with continuation tokens for large playlists (public or private)."""
        start_time = time.time()

        # Clean playlist ID if full URL was pasted
        clean_id = playlist_id.strip()
        if "list=" in clean_id:
            clean_id = clean_id.split("list=")[1].split("&")[0]

        logger.info("Fetching playlist", playlist_id=clean_id)

        access_token = cls._get_valid_access_token(oauth_credentials)
        if access_token:
            try:
                detail = cls._fetch_playlist_via_data_api(clean_id, access_token, max_tracks=max_tracks)
                duration = time.time() - start_time
                SYNC_DURATION_SECONDS.observe(duration)
                TRACKS_SYNCED_TOTAL.inc(len(detail.tracks))
                logger.info(
                    "Successfully fetched playlist via YouTube Data API v3",
                    playlist_id=clean_id,
                    track_count=len(detail.tracks),
                    duration_seconds=round(duration, 2),
                )
                return detail
            except Exception as data_api_err:
                logger.warning(
                    "YouTube Data API v3 fetch failed; falling back to public ytmusicapi fetch",
                    playlist_id=clean_id,
                    error=str(data_api_err),
                )

        # Unauthenticated / public ytmusicapi fetch
        client = YTMusic()
        raw_playlist = client.get_playlist(clean_id, limit=max_tracks)

        title = raw_playlist.get("title", "Untitled Playlist")
        description = raw_playlist.get("description", "")
        privacy = raw_playlist.get("privacy", "PRIVATE")
        thumbnails = raw_playlist.get("thumbnails", [])
        thumb_url = thumbnails[-1]["url"] if thumbnails else None
        raw_tracks = raw_playlist.get("tracks", [])

        tracks: list[Track] = []
        for idx, item in enumerate(raw_tracks):
            vid = item.get("videoId")
            if not vid:
                continue

            item_title = item.get("title", "Unknown Title")
            artists = [a.get("name") for a in item.get("artists", []) if a.get("name")]
            if not artists:
                artists = ["Unknown Artist"]
            album = item.get("album", {}).get("name") if item.get("album") else None
            duration_sec = item.get("duration_seconds", 0)
            duration_text = item.get("duration", "")
            set_video_id = item.get("setVideoId")
            item_thumbs = item.get("thumbnails", [])
            item_thumb = item_thumbs[-1]["url"] if item_thumbs else None

            tracks.append(
                Track(
                    video_id=vid,
                    title=item_title,
                    artists=artists,
                    album=album,
                    duration_seconds=duration_sec,
                    duration_text=duration_text,
                    set_video_id=set_video_id,
                    thumbnail_url=item_thumb,
                    original_position=idx,
                )
            )

        duration = time.time() - start_time
        SYNC_DURATION_SECONDS.observe(duration)
        TRACKS_SYNCED_TOTAL.inc(len(tracks))
        logger.info(
            "Successfully fetched playlist via ytmusicapi",
            playlist_id=clean_id,
            track_count=len(tracks),
            duration_seconds=round(duration, 2),
        )

        return PlaylistDetail(
            playlist_id=clean_id,
            title=title,
            description=description,
            track_count=len(tracks),
            privacy=privacy,
            thumbnail_url=thumb_url,
            tracks=tracks,
        )

    @classmethod
    def create_playlist_with_tracks(
        cls,
        title: str,
        description: str,
        video_ids: list[str],
        oauth_credentials: dict | str | None,
        privacy: str = "PRIVATE",
        batch_size: int = 50,
        progress_callback=None,
        track_titles: list[str] | None = None,
    ) -> str:
        """Creates a new playlist and populates it safely with polite pacing and 429 backoff."""
        if not oauth_credentials:
            raise ValueError("Authentication required to create playlists on YouTube")

        access_token = cls._get_valid_access_token(oauth_credentials)
        if access_token:
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            logger.info("Creating playlist via YouTube Data API v3", title=title, total_tracks=len(video_ids))

            def _create_pl() -> str:
                r = httpx.post(
                    f"{YT_DATA_API_BASE}/playlists",
                    headers=headers,
                    params={"part": "snippet,status"},
                    json={
                        "snippet": {"title": title, "description": description},
                        "status": {"privacyStatus": privacy.lower()},
                    },
                    timeout=15.0,
                )
                r.raise_for_status()
                return r.json()["id"]

            new_playlist_id = cls._execute_with_backoff(_create_pl)
            total = len(video_ids)

            for idx, vid in enumerate(video_ids):
                cls._polite_delay(extra_pause=1.0 if (idx > 0 and idx % 50 == 0) else 0.0)

                def _insert_item(v: str = vid) -> None:
                    r = httpx.post(
                        f"{YT_DATA_API_BASE}/playlistItems",
                        headers=headers,
                        params={"part": "snippet"},
                        json={
                            "snippet": {
                                "playlistId": new_playlist_id,
                                "resourceId": {"kind": "youtube#video", "videoId": v},
                            }
                        },
                        timeout=15.0,
                    )
                    r.raise_for_status()

                try:
                    cls._execute_with_backoff(_insert_item)
                except Exception as e:
                    if cls._is_quota_exceeded(e):
                        raise RuntimeError(
                            f"YouTube Data API daily quota exceeded after adding {idx} of {total} tracks "
                            f"(default Google Cloud limit is 10,000 units/day ≈ 200 writes). "
                            f"Quota resets at midnight Pacific Time."
                        ) from e
                    logger.warning("Skipping track that failed to insert", video_id=vid, error=str(e))

                if progress_callback:
                    label = track_titles[idx] if track_titles and idx < len(track_titles) else f"Track {idx + 1}"
                    progress_callback(idx + 1, total, label)

            logger.info("Playlist successfully created via YouTube Data API v3", playlist_id=new_playlist_id)
            return new_playlist_id

        # Fallback for browser-header auth
        client = cls.get_client(oauth_credentials)
        total = len(video_ids)
        first_batch = video_ids[:batch_size]
        remaining = video_ids[batch_size:]

        new_playlist_id = cls._execute_with_backoff(
            client.create_playlist,
            title=title,
            description=description,
            privacy_status=privacy,
            video_ids=first_batch if first_batch else None,
        )
        if progress_callback:
            progress_callback(len(first_batch), total, f"Inserted batch 1 ({len(first_batch)} tracks)")

        for i in range(0, len(remaining), batch_size):
            cls._polite_delay()
            chunk = remaining[i : i + batch_size]
            cls._execute_with_backoff(
                client.add_playlist_items,
                playlistId=new_playlist_id,
                videoIds=chunk,
                duplicates=True,
            )
            if progress_callback:
                done = min(total, len(first_batch) + i + len(chunk))
                progress_callback(done, total, f"Inserted {done} / {total} tracks")

        return new_playlist_id

    @classmethod
    def reorder_playlist_in_place(
        cls,
        playlist_id: str,
        desired_track_order: list[Track],
        oauth_credentials: dict | str | None,
        progress_callback=None,
    ) -> None:
        """
        Reorders tracks in an existing playlist to match desired_track_order.
        Applies jittered pacing and exponential backoff on HTTP 429/transient errors.
        """
        if not oauth_credentials:
            raise ValueError("Authentication required to reorder playlists")

        clean_id = playlist_id.split("list=")[-1].split("&")[0]
        access_token = cls._get_valid_access_token(oauth_credentials)

        if access_token:
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            logger.info(
                "Reordering playlist in-place via YouTube Data API v3",
                playlist_id=clean_id,
                track_count=len(desired_track_order),
            )
            total = len(desired_track_order)
            for idx, track in enumerate(desired_track_order):
                if not track.set_video_id:
                    if progress_callback:
                        progress_callback(idx + 1, total, track.title)
                    continue

                def _move_item(item_id: str = track.set_video_id, pos: int = idx, vid: str = track.video_id) -> None:
                    r = httpx.put(
                        f"{YT_DATA_API_BASE}/playlistItems",
                        headers=headers,
                        params={"part": "snippet"},
                        json={
                            "id": item_id,
                            "snippet": {
                                "playlistId": clean_id,
                                "resourceId": {"kind": "youtube#video", "videoId": vid},
                                "position": pos,
                            },
                        },
                        timeout=15.0,
                    )
                    r.raise_for_status()

                try:
                    cls._execute_with_backoff(_move_item)
                    if progress_callback:
                        progress_callback(idx + 1, total, track.title)
                    cls._polite_delay(extra_pause=1.5 if (idx > 0 and idx % 50 == 0) else 0.0)
                except Exception as e:
                    if cls._is_quota_exceeded(e):
                        raise RuntimeError(
                            f"YouTube Data API daily quota exceeded after reordering {idx} of {total} tracks "
                            f"(default Google Cloud limit is 10,000 units/day ≈ 200 writes). "
                            f"Quota resets at midnight Pacific Time."
                        ) from e
                    logger.warning("Error moving track via Data API v3", error=str(e), position=idx)
                    if progress_callback:
                        progress_callback(idx + 1, total, track.title)

            logger.info("Finished reordering playlist in-place via YouTube Data API v3", playlist_id=clean_id)
            return

        # Fallback for browser-header auth
        client = cls.get_client(oauth_credentials)
        total = len(desired_track_order)
        moves_executed = 0
        for i in range(total - 1):
            curr = desired_track_order[i]
            successor = desired_track_order[i + 1]
            if curr.set_video_id and successor.set_video_id:
                try:
                    cls._execute_with_backoff(
                        client.edit_playlist,
                        clean_id,
                        moveItem=(curr.set_video_id, successor.set_video_id),
                    )
                    moves_executed += 1
                    if progress_callback:
                        progress_callback(i + 1, total, curr.title)
                    extra_breather = 1.5 if moves_executed % 50 == 0 else 0.0
                    cls._polite_delay(extra_pause=extra_breather)
                except Exception as e:
                    logger.warning("Error moving track in playlist", error=str(e), index=i)
                    if progress_callback:
                        progress_callback(i + 1, total, curr.title)
        if progress_callback and total > 0:
            progress_callback(total, total, desired_track_order[-1].title)

    @staticmethod
    def start_device_oauth() -> dict[str, Any]:
        """
        Starts the Google Device Code OAuth flow using server-configured OAuth credentials.
        """
        if not settings.YTMUSIC_CLIENT_ID:
            raise ValueError(
                "Google OAuth is not configured on this server. Set YTMUSIC_CLIENT_ID and "
                "YTMUSIC_CLIENT_SECRET in .env using a Google Cloud 'TVs and Limited Input devices' OAuth client."
            )

        SCOPE = "https://www.googleapis.com/auth/youtube"

        response = httpx.post(
            GOOGLE_DEVICE_CODE_URL,
            data={"client_id": settings.YTMUSIC_CLIENT_ID, "scope": SCOPE},
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def poll_device_token(device_code: str) -> dict[str, Any]:
        """Polls Google for the completed authorization token and stamps expires_at."""
        if not settings.YTMUSIC_CLIENT_ID:
            raise ValueError(
                "Google OAuth is not configured on this server. Set YTMUSIC_CLIENT_ID and YTMUSIC_CLIENT_SECRET in .env."
            )

        response = httpx.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.YTMUSIC_CLIENT_ID,
                "client_secret": settings.YTMUSIC_CLIENT_SECRET or "",
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
            timeout=10.0,
        )
        data = response.json()
        if "access_token" in data and "expires_in" in data:
            data["expires_at"] = int(time.time()) + int(data["expires_in"])
        return data
