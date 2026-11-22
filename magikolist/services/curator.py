"""AI Curation Service with optional Google Gemini BYOK integration and smart fallback."""

import json
from google import genai
from google.genai import types
from magikolist.core.config import settings
from magikolist.core.monitoring import logger, AI_CURATIONS_TOTAL
from magikolist.db.models import Track
from magikolist.repositories.base import ITrackRepository
from magikolist.yt.adapter import YouTubeMusicAdapter


class AiCuratorService:
    """Selects tracks matching natural language moods/prompts strictly from the user's library."""

    def __init__(self, track_repo: ITrackRepository):
        self.track_repo = track_repo

    def curate_playlist(
        self,
        playlist_id: str,
        prompt: str,
        target_count: int = 50,
        custom_title: str | None = None,
        gemini_api_key: str | None = None,
        oauth_token: dict | str | None = None,
        tracks: list[Track] | None = None,
    ) -> tuple[list[Track], str | None]:
        """
        Evaluates prompt against catalog using Gemini.
        Returns: (curated_tracks, created_youtube_playlist_id)
        """
        if not tracks:
            tracks = self.track_repo.get_tracks(playlist_id)
        if not tracks:
            playlist_detail = YouTubeMusicAdapter.fetch_playlist(playlist_id, oauth_credentials=oauth_token)
            tracks = playlist_detail.tracks
        if not tracks:
            raise ValueError(f"No tracks found for playlist {playlist_id}. Please sync playlist first.")

        # Determine effective API key
        api_key = gemini_api_key or settings.DEFAULT_GEMINI_API_KEY
        if not api_key:
            raise ValueError(
                "Gemini API key not provided. Please provide your Google Gemini API key in Settings or with this request."
            )

        # Prepare a compact catalog representation for the LLM
        catalog_sample = [
            {
                "id": t.video_id,
                "title": t.title,
                "artists": ", ".join(t.artists),
            }
            for t in tracks
        ]

        logger.info(
            "Curating playlist via Gemini AI",
            prompt=prompt,
            target_count=target_count,
            catalog_size=len(tracks),
        )

        system_instruction = (
            "You are an expert music curator. You are provided with a user's personal song catalog "
            "and a mood/vibe prompt. Your task is to select songs STRICTLY from the provided catalog "
            "that best match the user's requested vibe. Do not invent any songs not in the list. "
            "Return a clean JSON array of video IDs: [\"id1\", \"id2\", ...]."
        )

        user_content = (
            f"Vibe / Prompt: {prompt}\n"
            f"Target song count: up to {target_count} songs\n"
            f"Song Catalog (JSON):\n{json.dumps(catalog_sample)}"
        )

        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=user_content,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.3,
                ),
            )

            response_text = response.text or "[]"
            selected_ids = json.loads(response_text)
            if isinstance(selected_ids, dict) and "songs" in selected_ids:
                selected_ids = selected_ids["songs"]
            elif isinstance(selected_ids, dict) and "video_ids" in selected_ids:
                selected_ids = selected_ids["video_ids"]

            # Filter catalog tracks matching selected IDs
            track_map = {t.video_id: t for t in tracks}
            matched_tracks = [track_map[vid] for vid in selected_ids if vid in track_map]

            if not matched_tracks:
                # Fallback: simple text match if model returned none
                matched_tracks = self._keyword_fallback(tracks, prompt, target_count)

            # Limit to requested target count
            matched_tracks = matched_tracks[:target_count]

            created_yt_id = None
            if oauth_token:
                title = custom_title or f"[Vibe] {prompt[:30].strip()}"
                desc = f"AI Curated playlist based on '{prompt}'. Sourced from master playlist ({len(matched_tracks)} tracks)."
                video_ids = [t.video_id for t in matched_tracks]
                created_yt_id = YouTubeMusicAdapter.create_playlist_with_tracks(
                    title=title,
                    description=desc,
                    video_ids=video_ids,
                    oauth_credentials=oauth_token,
                )

            AI_CURATIONS_TOTAL.labels(status="success").inc()
            logger.info("Successfully curated AI playlist", matched_count=len(matched_tracks))
            return matched_tracks, created_yt_id

        except Exception as e:
            AI_CURATIONS_TOTAL.labels(status="error").inc()
            logger.error("Failed in AI curation", error=str(e))
            raise

    @staticmethod
    def _keyword_fallback(tracks: list[Track], query: str, limit: int) -> list[Track]:
        """Simple keyword matching fallback."""
        query_words = set(query.lower().split())
        matched = []
        for t in tracks:
            haystack = f"{t.title} {' '.join(t.artists)} {t.album or ''}".lower()
            if any(w in haystack for w in query_words if len(w) > 3):
                matched.append(t)
            if len(matched) >= limit:
                break
        return matched if matched else tracks[:limit]
