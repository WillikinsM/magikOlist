"""Main FastAPI application for Magikolist."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from magikolist.core.config import settings
from magikolist.core.monitoring import MetricsMiddleware, logger
from magikolist.core.security import SecurityHeadersMiddleware, RateLimiterMiddleware
from magikolist.db.database import db_manager
from magikolist.api.routes import auth, playlists, shuffle, blocks, curate, metrics


_scheduler = None


def reschedule_automation_job(day_of_week: str = "sun", rotation_time: str = "03:00") -> None:
    """Reschedules the background automation job live when the user updates their schedule."""
    global _scheduler
    if not _scheduler:
        return
    try:
        from apscheduler.triggers.cron import CronTrigger

        parts = (rotation_time or "03:00").split(":")
        hour = max(0, min(23, int(parts[0]))) if len(parts) >= 1 and parts[0].isdigit() else 3
        minute = max(0, min(59, int(parts[1]))) if len(parts) >= 2 and parts[1].isdigit() else 0
        dow = "*" if day_of_week == "daily" else (day_of_week or "sun")

        _scheduler.reschedule_job(
            "magikolist_auto_rotation",
            trigger=CronTrigger(day_of_week=dow, hour=hour, minute=minute),
        )
        logger.info("Rescheduled background automation job", day_of_week=dow, hour=hour, minute=minute)
    except Exception as e:
        logger.warning("Could not reschedule automation job", error=str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes database and background scheduler on startup."""
    global _scheduler
    logger.info("Starting Magikolist application", version=settings.APP_VERSION)
    db_manager.init_db()

    # Optional background scheduler for 24/7 automation users
    if settings.ENABLE_SCHEDULER:
        try:
            from apscheduler.schedulers.asyncio import AsyncIOScheduler
            from apscheduler.triggers.cron import CronTrigger
            from magikolist.repositories.sqlite import SQLiteUserProfileRepository

            _scheduler = AsyncIOScheduler()

            async def scheduled_weekly_rotation():
                import json
                from magikolist.core.security import vault
                from magikolist.repositories.sqlite import (
                    SQLitePlaylistRepository,
                    SQLiteTrackRepository,
                    SQLiteUserProfileRepository,
                )
                from magikolist.services.partitioner import CarPartitionerService
                from magikolist.yt.adapter import YouTubeMusicAdapter

                logger.info("Running scheduled offline playlist rotation job")
                profile_repo = SQLiteUserProfileRepository()
                profile = profile_repo.get_profile("default")
                if not profile.enable_cloud_automation:
                    logger.info("Scheduled rotation skipped: 24/7 automation is disabled")
                    return

                enc_oauth, _ = profile_repo.get_encrypted_tokens("default")
                if not enc_oauth:
                    logger.warning("Scheduled rotation skipped: no encrypted OAuth token found")
                    return

                try:
                    oauth_token = json.loads(vault.decrypt(enc_oauth, user_salt="default"))
                    playlist_repo = SQLitePlaylistRepository()
                    track_repo = SQLiteTrackRepository()

                    target_id = profile.target_playlist_id
                    if not target_id:
                        saved_playlists = playlist_repo.list_playlists()
                        if saved_playlists:
                            target_id = saved_playlists[0].playlist_id

                    if not target_id:
                        logger.warning("Scheduled rotation skipped: no target playlist configured")
                        return

                    playlist_detail = YouTubeMusicAdapter.fetch_playlist(target_id, oauth_credentials=oauth_token)
                    playlist_repo.save_playlist(playlist_detail)
                    track_repo.save_tracks(playlist_detail.playlist_id, playlist_detail.tracks)

                    batch_size = min(150, profile.preferred_block_size or 150)
                    if profile.automation_mode == "in_place_top150":
                        from magikolist.repositories.sqlite import SQLiteBackupRepository
                        from magikolist.services.shuffler import ShuffleService, FisherYatesShuffleStrategy

                        # Load already-rotated video IDs for this playlist so every day pulls the next 150 fresh tracks
                        with db_manager.get_connection() as conn:
                            rows = conn.execute(
                                "SELECT video_id FROM car_rotation_history WHERE playlist_id = ?",
                                (playlist_detail.playlist_id,),
                            ).fetchall()
                            seen_ids = [r["video_id"] for r in rows]

                            if len(seen_ids) >= len(playlist_detail.tracks) and playlist_detail.tracks:
                                conn.execute(
                                    "DELETE FROM car_rotation_history WHERE playlist_id = ?",
                                    (playlist_detail.playlist_id,),
                                )
                                seen_ids = []

                        shuffle_service = ShuffleService(
                            SQLiteBackupRepository(),
                            track_repo,
                            FisherYatesShuffleStrategy(),
                        )
                        moved_tracks, _ = shuffle_service.execute_shuffle(
                            playlist_id=playlist_detail.playlist_id,
                            playlist_title=playlist_detail.title,
                            tracks=playlist_detail.tracks,
                            mode="in_place",
                            oauth_token=oauth_token,
                            persist_to_server=True,
                            max_moves=batch_size,
                            seen_video_ids=seen_ids,
                        )
                        track_repo.mark_tracks_in_rotation(
                            playlist_detail.playlist_id,
                            [t.video_id for t in moved_tracks],
                        )
                        logger.info(
                            "Scheduled daily Top-150 in-place rotation completed",
                            target_playlist_id=target_id,
                            moved_count=len(moved_tracks),
                            cycle_seen_total=len(seen_ids) + len(moved_tracks),
                            playlist_total=len(playlist_detail.tracks),
                        )
                    else:
                        partitioner = CarPartitionerService(track_repo)
                        rotation = partitioner.refresh_rolling_rotation(
                            master_playlist_id=playlist_detail.playlist_id,
                            rotation_size=batch_size,
                            oauth_token=oauth_token,
                            playlist_name=playlist_detail.title,
                            persist_history=True,
                        )
                        logger.info(
                            "Scheduled offline rotation playlist completed",
                            target_playlist_id=target_id,
                            created_playlist_id=rotation.playlist_id,
                            track_count=rotation.total_tracks,
                        )
                except Exception as exc:
                    logger.error("Scheduled offline rotation failed", error=str(exc))

            profile = SQLiteUserProfileRepository().get_profile("default")
            dow = "*" if profile.rotation_day == "daily" else (profile.rotation_day or settings.ROTATION_CRON_DAY_OF_WEEK)
            parts = (profile.rotation_time or "03:00").split(":")
            hour = max(0, min(23, int(parts[0]))) if len(parts) >= 1 and parts[0].isdigit() else settings.ROTATION_CRON_HOUR
            minute = max(0, min(59, int(parts[1]))) if len(parts) >= 2 and parts[1].isdigit() else settings.ROTATION_CRON_MINUTE

            _scheduler.add_job(
                scheduled_weekly_rotation,
                CronTrigger(day_of_week=dow, hour=hour, minute=minute),
                id="magikolist_auto_rotation",
                replace_existing=True,
            )
            _scheduler.start()
            logger.info("Started background automation scheduler", day_of_week=dow, hour=hour, minute=minute)
        except Exception as e:
            logger.warning("Could not start background scheduler", error=str(e))

    yield

    if _scheduler:
        _scheduler.shutdown()
        _scheduler = None
    logger.info("Magikolist application stopped")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# 1. Observability metrics middleware
app.add_middleware(MetricsMiddleware)

# 2. Rate limiting middleware
app.add_middleware(RateLimiterMiddleware, max_requests=settings.RATE_LIMIT_PER_MINUTE)

# 3. OWASP Security Headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# 4. CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth.router)
app.include_router(playlists.router)
app.include_router(shuffle.router)
app.include_router(blocks.router)
app.include_router(curate.router)
app.include_router(metrics.router)


# Static assets & Preact SPA mount
FRONTEND_DIST = Path(__file__).parent.parent / "static"
if not FRONTEND_DIST.exists():
    # Development path
    FRONTEND_DIST = Path(__file__).parent.parent.parent / "frontend" / "dist"

if FRONTEND_DIST.exists():
    FRONTEND_DIST_ROOT = os.path.realpath(str(FRONTEND_DIST))
    INDEX_HTML_PATH = os.path.join(FRONTEND_DIST_ROOT, "index.html")
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        rel_path = full_path.lstrip("/")
        candidate = os.path.realpath(os.path.join(FRONTEND_DIST_ROOT, rel_path))
        if candidate.startswith(FRONTEND_DIST_ROOT + os.sep) and os.path.isfile(candidate):
            headers = {"Cache-Control": "no-cache"} if rel_path == "sw.js" else None
            return FileResponse(candidate, headers=headers)
        return FileResponse(INDEX_HTML_PATH)
else:
    # Fallback pre-rendered landing page when frontend is not yet built
    @app.get("/")
    async def fallback_index():
        return HTMLResponse(
            """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Magikolist - YouTube Music True Shuffle & Car Blocks</title>
    <meta name="description" content="Intelligent YouTube Music true-shuffle, car-friendly offline block division, and AI playlist curation.">
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0f172a; color: #f8fafc; padding: 2rem; max-width: 800px; margin: 0 auto; }
        h1 { color: #38bdf8; }
        .card { background: #1e293b; padding: 1.5rem; border-radius: 8px; margin-top: 1rem; border: 1px solid #334155; }
        a { color: #38bdf8; text-decoration: none; }
    </style>
</head>
<body>
    <h1>Magikolist API Server</h1>
    <div class="card">
        <p>The backend API is running successfully.</p>
        <p>Health checks: <a href="/healthz">/healthz</a> | Metrics: <a href="/metrics">/metrics</a></p>
    </div>
</body>
</html>"""
        )
