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
        """
        Fetches complete playlist with continuation tokens (public, unlisted, or private).
        Uses ytmusicapi FIRST (0 Google Cloud API quota units + real durations, albums, and
        InnerTube setVideoIds for zero-quota in-place reordering). Falls back to YouTube Data
        API v3 only if ytmusicapi cannot read a private playlist.
        """
        start_time = time.time()

        # Clean playlist ID if full URL was pasted
        clean_id = playlist_id.strip()
        if "list=" in clean_id:
            clean_id = clean_id.split("list=")[1].split("&")[0]

        logger.info("Fetching playlist", playlist_id=clean_id)

        raw_playlist = None
        if oauth_credentials:
            try:
                auth_client = cls.get_client(oauth_credentials)
                raw_playlist = cls._execute_with_backoff(auth_client.get_playlist, clean_id, limit=max_tracks)
            except Exception as auth_ytm_err:
                logger.warning(
                    "Authenticated ytmusicapi fetch failed; trying public ytmusicapi fetch",
                    playlist_id=clean_id,
                    error=str(auth_ytm_err),
                )

        if raw_playlist is None:
            try:
                public_client = YTMusic()
                raw_playlist = cls._execute_with_backoff(public_client.get_playlist, clean_id, limit=max_tracks)
            except Exception as pub_ytm_err:
                logger.warning(
                    "Public ytmusicapi fetch failed; falling back to YouTube Data API v3",
                    playlist_id=clean_id,
                    error=str(pub_ytm_err),
                )

        if raw_playlist is not None:
            title = raw_playlist.get("title", "Untitled Playlist")
            description = raw_playlist.get("description", "") or ""
            privacy_raw = str(raw_playlist.get("privacy", "PRIVATE")).upper()
            privacy = privacy_raw if privacy_raw in ("PRIVATE", "PUBLIC", "UNLISTED") else "PRIVATE"
            thumbnails = raw_playlist.get("thumbnails", [])
            thumb_url = thumbnails[-1]["url"] if thumbnails else None
            raw_tracks = raw_playlist.get("tracks", [])
            author_obj = raw_playlist.get("author")
            playlist_owner_name = (
                author_obj.get("name")
                if isinstance(author_obj, dict)
                else (str(author_obj) if author_obj else None)
            )
            playlist_owner_id = author_obj.get("id") if isinstance(author_obj, dict) else None
            contributor_map = cls._fetch_playlist_contributors(clean_id)

            tracks: list[Track] = []
            for idx, item in enumerate(raw_tracks):
                vid = item.get("videoId")
                if not vid:
                    continue

                item_title = item.get("title", "Unknown Title")
                artists = [a.get("name") for a in item.get("artists", []) if a.get("name")]
                if not artists:
                    artists = ["Unknown Artist"]
                album = item.get("album", {}).get("name") if isinstance(item.get("album"), dict) else None
                duration_sec = item.get("duration_seconds", 0) or 0
                duration_text = item.get("duration", "") or ""
                set_video_id = item.get("setVideoId")
                item_thumbs = item.get("thumbnails", [])
                item_thumb = item_thumbs[-1]["url"] if item_thumbs else None
                contrib_info = contributor_map.get(vid)
                added_by_name = contrib_info[0] if contrib_info else playlist_owner_name
                added_by_id = contrib_info[1] if contrib_info else playlist_owner_id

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
                        added_by=added_by_name,
                        added_by_id=added_by_id,
                    )
                )

            duration = time.time() - start_time
            SYNC_DURATION_SECONDS.observe(duration)
            TRACKS_SYNCED_TOTAL.inc(len(tracks))
            logger.info(
                "Successfully fetched playlist via ytmusicapi (0 API quota)",
                playlist_id=clean_id,
                track_count=len(tracks),
                duration_seconds=round(duration, 2),
            )

            return PlaylistDetail(
                playlist_id=clean_id,
                title=title,
                description=description,
                track_count=len(tracks),
                privacy=privacy,  # type: ignore[arg-type]
                thumbnail_url=thumb_url,
                author=playlist_owner_name,
                tracks=tracks,
            )

        # Fallback: YouTube Data API v3 (for private playlists when ytmusicapi cannot read them)
        access_token = cls._get_valid_access_token(oauth_credentials)
        if not access_token:
            raise ValueError(f"Could not fetch playlist '{clean_id}'. Connect your YouTube account if it is private.")

        detail = cls._fetch_playlist_via_data_api(clean_id, access_token, max_tracks=max_tracks)
        duration = time.time() - start_time
        SYNC_DURATION_SECONDS.observe(duration)
        TRACKS_SYNCED_TOTAL.inc(len(detail.tracks))
        logger.info(
            "Successfully fetched private playlist via YouTube Data API v3 fallback",
            playlist_id=clean_id,
            track_count=len(detail.tracks),
            duration_seconds=round(duration, 2),
        )
        return detail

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
        """
        Creates a new playlist and populates it in 50-track batches via ytmusicapi (0 Google Cloud
        API quota units). Falls back to YouTube Data API v3 only for small playlists (<=180 tracks)
        if ytmusicapi auth is rejected.
        """
        if not oauth_credentials:
            raise ValueError("Authentication required to create playlists on YouTube")

        total = len(video_ids)
        try:
            client = cls.get_client(oauth_credentials)
            first_batch = video_ids[:batch_size]
            remaining = video_ids[batch_size:]

            logger.info("Creating playlist via ytmusicapi (0 API quota)", title=title, total_tracks=total)
            new_playlist_id = cls._execute_with_backoff(
                client.create_playlist,
                title=title,
                description=description,
                privacy_status=privacy,
                video_ids=first_batch if first_batch else None,
            )
            if not isinstance(new_playlist_id, str) or not new_playlist_id:
                raise RuntimeError(f"Unexpected create_playlist response: {new_playlist_id}")

            if progress_callback:
                progress_callback(len(first_batch), total, f"Added batch 1 ({len(first_batch)} / {total})")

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
                    progress_callback(done, total, f"Added {done} / {total} tracks")

            logger.info("Playlist created via ytmusicapi (0 API quota)", playlist_id=new_playlist_id)
            return new_playlist_id
        except Exception as ytm_err:
            logger.warning("ytmusicapi create_playlist failed; using YouTube Data API v3", error=str(ytm_err), total_tracks=total)
            access_token = cls._get_valid_access_token(oauth_credentials)
            if not access_token:
                raise

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            logger.info("Creating playlist via YouTube Data API v3", title=title, total_tracks=total)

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
                            f"YouTube Data API daily quota exceeded after adding {idx} of {total} tracks."
                        ) from e
                    logger.warning("Skipping track that failed to insert", video_id=vid, error=str(e))

                if progress_callback:
                    label = track_titles[idx] if track_titles and idx < len(track_titles) else f"Track {idx + 1}"
                    progress_callback(idx + 1, total, label)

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
        1. Tries ytmusicapi (0 Google Cloud API quota units) using backwards moveItem ordering
           so every track lands in the exact desired position.
        2. Never silently succeeds if 0 moves were executed.
        3. For small playlists (<=180 tracks), falls back to YouTube Data API v3 if ytmusicapi
           cannot authenticate with custom OAuth. For larger playlists, raises a clear error
           guiding the user to enable Zero-Quota Browser Session in Settings.
        """
        if not oauth_credentials:
            raise ValueError("Authentication required to reorder playlists")

        clean_id = playlist_id.split("list=")[-1].split("&")[0]
        total = len(desired_track_order)
        if total <= 1:
            return

        ytm_error: Exception | None = None
        client = cls.get_client(oauth_credentials)

        logger.info(
            "Reordering playlist in-place via ytmusicapi (0 API quota)",
            playlist_id=clean_id,
            track_count=total,
        )

        # Ensure we have InnerTube setVideoIds (public fetches return None; Data API returns long IDs)
        working_order = list(desired_track_order)
        needs_svid_refresh = any(not t.set_video_id or len(t.set_video_id) > 32 for t in working_order)
        if needs_svid_refresh:
            try:
                fresh = cls._execute_with_backoff(client.get_playlist, clean_id, limit=None)
                vid_to_set_ids: dict[str, list[str]] = {}
                for item in fresh.get("tracks", []):
                    vid = item.get("videoId")
                    svid = item.get("setVideoId")
                    if vid and svid:
                        vid_to_set_ids.setdefault(vid, []).append(svid)
                refreshed: list[Track] = []
                for t in working_order:
                    pool = vid_to_set_ids.get(t.video_id)
                    svid = pool.pop(0) if pool else None
                    refreshed.append(t.model_copy(update={"set_video_id": svid}))
                working_order = refreshed
            except Exception as refresh_err:
                ytm_error = refresh_err
                logger.warning("Could not refresh InnerTube setVideoIds via ytmusicapi", error=str(refresh_err))

        has_innertube_ids = (
            ytm_error is None
            and sum(1 for t in working_order if t.set_video_id and len(t.set_video_id) <= 32) >= 2
        )

        moves_executed = 0
        if has_innertube_ids:
            consecutive_errors = 0
            # IMPORTANT: Iterate BACKWARDS! edit_playlist(moveItem=(A, B)) moves A directly BEFORE B.
            # Moving T[n-2] before T[n-1], then T[n-3] before T[n-2], ..., T[0] before T[1]
            # guarantees the exact final order [T[0], T[1], ..., T[n-1]].
            for step_idx, i in enumerate(range(total - 2, -1, -1)):
                curr = working_order[i]
                successor = working_order[i + 1]
                if curr.set_video_id and successor.set_video_id:
                    try:
                        cls._execute_with_backoff(
                            client.edit_playlist,
                            clean_id,
                            moveItem=(curr.set_video_id, successor.set_video_id),
                        )
                        moves_executed += 1
                        consecutive_errors = 0
                        if progress_callback:
                            progress_callback(step_idx + 1, total - 1, curr.title)
                        extra_breather = 1.5 if moves_executed % 50 == 0 else 0.0
                        cls._polite_delay(extra_pause=extra_breather)
                    except Exception as e:
                        consecutive_errors += 1
                        ytm_error = e
                        logger.warning("Error moving track via ytmusicapi", error=str(e), index=i)
                        if consecutive_errors >= 3 and moves_executed == 0:
                            break
                        if progress_callback:
                            progress_callback(step_idx + 1, total - 1, curr.title)

        if moves_executed > 0:
            if progress_callback:
                progress_callback(total, total, working_order[0].title)
            logger.info(
                "Finished reordering playlist in-place via ytmusicapi (0 API quota)",
                playlist_id=clean_id,
                moves_executed=moves_executed,
            )
            return

        # Official YouTube Data API v3 reorder (works with Google OAuth on any playlist size within quota)
        access_token = cls._get_valid_access_token(oauth_credentials)
        if access_token:
            logger.info(
                "Reordering playlist in-place via YouTube Data API v3",
                playlist_id=clean_id,
                track_count=total,
            )
            # Fetch official Data API playlistItem IDs so PUT /playlistItems succeeds
            data_detail = cls._fetch_playlist_via_data_api(clean_id, access_token)
            vid_to_item_ids: dict[str, list[str]] = {}
            for item in data_detail.tracks:
                if item.set_video_id:
                    vid_to_item_ids.setdefault(item.video_id, []).append(item.set_video_id)

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            data_moves = 0
            for idx, track in enumerate(desired_track_order):
                pool = vid_to_item_ids.get(track.video_id)
                item_id = pool.pop(0) if pool else None
                if not item_id:
                    if progress_callback:
                        progress_callback(idx + 1, total, track.title)
                    continue

                def _move_item(iid: str = item_id, pos: int = idx, vid: str = track.video_id) -> None:
                    r = httpx.put(
                        f"{YT_DATA_API_BASE}/playlistItems",
                        headers=headers,
                        params={"part": "snippet"},
                        json={
                            "id": iid,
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
                    data_moves += 1
                    if progress_callback:
                        progress_callback(idx + 1, total, track.title)
                    cls._polite_delay(extra_pause=1.5 if (idx > 0 and idx % 50 == 0) else 0.0)
                except Exception as e:
                    if cls._is_quota_exceeded(e):
                        raise RuntimeError(
                            f"YouTube Data API daily quota exceeded after moving {data_moves} of {total} tracks."
                        ) from e
                    logger.warning("Error moving track via Data API v3", error=str(e), position=idx)

            if data_moves == 0:
                raise RuntimeError(
                    "Could not reorder this playlist. Make sure your connected Google account has edit permission on this playlist."
                )
            logger.info("Finished reordering small playlist via YouTube Data API v3", playlist_id=clean_id, moves=data_moves)
            return

        raise RuntimeError(
            f"Could not reorder {total:,} tracks in-place using Google OAuth alone "
            f"(YouTube Music blocks custom Google Cloud OAuth on its unlimited reorder endpoint, "
            f"and YouTube Data API v3 limits writes to ~200 tracks/day). "
            f"Enable 'Zero-Quota Browser Session' in Settings to shuffle {total:,}+ tracks in-place with 0 API quota."
        )

    @staticmethod
    def start_device_oauth() -> dict[str, Any]:
        """
        Starts the YouTube TV Device Code OAuth flow via ytmusicapi's OAuthCredentials
        so the resulting token works natively on ytmusicapi (0 API quota) AND YouTube Data API v3.
        """
        if not settings.YTMUSIC_CLIENT_ID:
            raise ValueError(
                "Google OAuth is not configured on this server. Set YTMUSIC_CLIENT_ID and "
                "YTMUSIC_CLIENT_SECRET in .env using a Google Cloud 'TVs and Limited Input devices' OAuth client."
            )

        creds = OAuthCredentials(
            client_id=settings.YTMUSIC_CLIENT_ID,
            client_secret=settings.YTMUSIC_CLIENT_SECRET or "",
        )
        return dict(creds.get_code())

    @staticmethod
    def poll_device_token(device_code: str) -> dict[str, Any]:
        """Polls Google for the completed authorization token via ytmusicapi's OAuthCredentials."""
        if not settings.YTMUSIC_CLIENT_ID:
            raise ValueError(
                "Google OAuth is not configured on this server. Set YTMUSIC_CLIENT_ID and YTMUSIC_CLIENT_SECRET in .env."
            )

        creds = OAuthCredentials(
            client_id=settings.YTMUSIC_CLIENT_ID,
            client_secret=settings.YTMUSIC_CLIENT_SECRET or "",
        )
        data = dict(creds.token_from_code(device_code))
        if "access_token" in data and "expires_in" in data:
            data["expires_at"] = int(time.time()) + int(data["expires_in"])
        return data
