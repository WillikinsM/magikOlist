"""SQLite implementations of repositories using parameterized queries."""

import json
from datetime import datetime
from magikolist.db.database import DatabaseManager, db_manager
from magikolist.db.models import (
    PlaylistDetail,
    PlaylistSummary,
    Track,
    BackupSnapshot,
    UserProfileSettings,
)
from magikolist.repositories.base import (
    IPlaylistRepository,
    ITrackRepository,
    IBackupRepository,
    IUserProfileRepository,
)


class SQLitePlaylistRepository(IPlaylistRepository):
    def __init__(self, db: DatabaseManager = db_manager):
        self.db = db

    def save_playlist(self, playlist: PlaylistDetail, user_id: str = "default") -> None:
        with self.db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO playlists (playlist_id, user_id, title, description, track_count, privacy, thumbnail_url, last_synced)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(playlist_id) DO UPDATE SET
                    title=excluded.title,
                    description=excluded.description,
                    track_count=excluded.track_count,
                    privacy=excluded.privacy,
                    thumbnail_url=excluded.thumbnail_url,
                    last_synced=CURRENT_TIMESTAMP
                """,
                (
                    playlist.playlist_id,
                    user_id,
                    playlist.title,
                    playlist.description,
                    len(playlist.tracks),
                    playlist.privacy,
                    playlist.thumbnail_url,
                ),
            )

    def get_playlist(self, playlist_id: str) -> PlaylistDetail | None:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM playlists WHERE playlist_id = ?", (playlist_id,)
            )
            row = cursor.fetchone()
            if not row:
                return None

            summary = PlaylistSummary(
                playlist_id=row["playlist_id"],
                title=row["title"],
                description=row["description"],
                track_count=row["track_count"],
                privacy=row["privacy"],
                thumbnail_url=row["thumbnail_url"],
                last_synced=datetime.fromisoformat(row["last_synced"]) if row["last_synced"] else None,
            )
            track_repo = SQLiteTrackRepository(self.db)
            tracks = track_repo.get_tracks(playlist_id)
            return PlaylistDetail(**summary.model_dump(), tracks=tracks)

    def list_playlists(self, user_id: str = "default") -> list[PlaylistSummary]:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM playlists WHERE user_id = ? ORDER BY last_synced DESC",
                (user_id,),
            )
            results = []
            for row in cursor.fetchall():
                results.append(
                    PlaylistSummary(
                        playlist_id=row["playlist_id"],
                        title=row["title"],
                        description=row["description"],
                        track_count=row["track_count"],
                        privacy=row["privacy"],
                        thumbnail_url=row["thumbnail_url"],
                        last_synced=datetime.fromisoformat(row["last_synced"]) if row["last_synced"] else None,
                    )
                )
            return results

    def delete_playlist(self, playlist_id: str) -> None:
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM playlists WHERE playlist_id = ?", (playlist_id,))


class SQLiteTrackRepository(ITrackRepository):
    def __init__(self, db: DatabaseManager = db_manager):
        self.db = db

    def save_tracks(self, playlist_id: str, tracks: list[Track]) -> None:
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM tracks WHERE playlist_id = ?", (playlist_id,))
            rows = [
                (
                    playlist_id,
                    t.video_id,
                    t.set_video_id,
                    t.title,
                    json.dumps(t.artists),
                    t.album,
                    t.duration_seconds,
                    t.duration_text,
                    t.thumbnail_url,
                    idx,
                )
                for idx, t in enumerate(tracks)
            ]
            conn.executemany(
                """
                INSERT INTO tracks (
                    playlist_id, video_id, set_video_id, title, artists_json,
                    album, duration_seconds, duration_text, thumbnail_url, position
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def get_tracks(self, playlist_id: str) -> list[Track]:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM tracks WHERE playlist_id = ? ORDER BY position ASC",
                (playlist_id,),
            )
            tracks = []
            for row in cursor.fetchall():
                artists = json.loads(row["artists_json"]) if row["artists_json"] else []
                tracks.append(
                    Track(
                        video_id=row["video_id"],
                        set_video_id=row["set_video_id"],
                        title=row["title"],
                        artists=artists,
                        album=row["album"],
                        duration_seconds=row["duration_seconds"],
                        duration_text=row["duration_text"],
                        thumbnail_url=row["thumbnail_url"],
                        original_position=row["position"],
                    )
                )
            return tracks

    def get_car_rotation_candidates(self, playlist_id: str, limit: int = 150) -> list[Track]:
        """Returns candidate tracks sorted by least recently included in car rotation."""
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT t.*, COALESCE(h.times_included, 0) as times_played, h.last_included_at
                FROM tracks t
                LEFT JOIN car_rotation_history h ON t.video_id = h.video_id
                WHERE t.playlist_id = ?
                ORDER BY times_played ASC, RANDOM()
                LIMIT ?
                """,
                (playlist_id, limit),
            )
            candidates = []
            for row in cursor.fetchall():
                artists = json.loads(row["artists_json"]) if row["artists_json"] else []
                candidates.append(
                    Track(
                        video_id=row["video_id"],
                        set_video_id=row["set_video_id"],
                        title=row["title"],
                        artists=artists,
                        album=row["album"],
                        duration_seconds=row["duration_seconds"],
                        duration_text=row["duration_text"],
                        thumbnail_url=row["thumbnail_url"],
                        original_position=row["position"],
                    )
                )
            return candidates

    def mark_tracks_in_rotation(self, playlist_id: str, video_ids: list[str]) -> None:
        with self.db.get_connection() as conn:
            for vid in video_ids:
                conn.execute(
                    """
                    INSERT INTO car_rotation_history (video_id, playlist_id, times_included, last_included_at)
                    VALUES (?, ?, 1, CURRENT_TIMESTAMP)
                    ON CONFLICT(video_id) DO UPDATE SET
                        times_included = times_included + 1,
                        last_included_at = CURRENT_TIMESTAMP
                    """,
                    (vid, playlist_id),
                )


class SQLiteBackupRepository(IBackupRepository):
    def __init__(self, db: DatabaseManager = db_manager):
        self.db = db

    def create_snapshot(self, snapshot: BackupSnapshot) -> None:
        tracks_data = [t.model_dump() for t in snapshot.tracks]
        with self.db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO backups (snapshot_id, playlist_id, playlist_title, created_at, track_count, tracks_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.snapshot_id,
                    snapshot.playlist_id,
                    snapshot.playlist_title,
                    snapshot.created_at.isoformat(),
                    snapshot.track_count,
                    json.dumps(tracks_data),
                ),
            )

    def get_snapshot(self, snapshot_id: str) -> BackupSnapshot | None:
        with self.db.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM backups WHERE snapshot_id = ?", (snapshot_id,))
            row = cursor.fetchone()
            if not row:
                return None
            tracks_raw = json.loads(row["tracks_json"])
            tracks = [Track(**t) for t in tracks_raw]
            return BackupSnapshot(
                snapshot_id=row["snapshot_id"],
                playlist_id=row["playlist_id"],
                playlist_title=row["playlist_title"],
                created_at=datetime.fromisoformat(row["created_at"]),
                track_count=row["track_count"],
                tracks=tracks,
            )

    def list_snapshots(self, playlist_id: str, limit: int = 10) -> list[BackupSnapshot]:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM backups WHERE playlist_id = ? ORDER BY created_at DESC LIMIT ?",
                (playlist_id, limit),
            )
            results = []
            for row in cursor.fetchall():
                tracks_raw = json.loads(row["tracks_json"])
                tracks = [Track(**t) for t in tracks_raw]
                results.append(
                    BackupSnapshot(
                        snapshot_id=row["snapshot_id"],
                        playlist_id=row["playlist_id"],
                        playlist_title=row["playlist_title"],
                        created_at=datetime.fromisoformat(row["created_at"]),
                        track_count=row["track_count"],
                        tracks=tracks,
                    )
                )
            return results


class SQLiteUserProfileRepository(IUserProfileRepository):
    def __init__(self, db: DatabaseManager = db_manager):
        self.db = db

    def get_profile(self, user_id: str = "default") -> UserProfileSettings:
        with self.db.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                return UserProfileSettings(user_id=user_id)
            from magikolist.core.security import vault
            decrypted_key = None
            if row["encrypted_gemini_key"]:
                try:
                    decrypted_key = vault.decrypt(row["encrypted_gemini_key"], user_salt=user_id)
                except Exception:
                    pass

            return UserProfileSettings(
                user_id=user_id,
                enable_cloud_automation=bool(row["enable_cloud_automation"]),
                has_encrypted_oauth=bool(row["encrypted_oauth_token"]),
                has_gemini_key=bool(row["encrypted_gemini_key"]),
                gemini_key_masked=vault.mask(decrypted_key) if decrypted_key else None,
                preferred_block_size=row["preferred_block_size"] or 150,
                target_playlist_id=row["target_playlist_id"],
                rotation_day=row["rotation_day"] or "sun",
                rotation_time=row["rotation_time"] or "03:00",
                automation_mode=(
                    row["automation_mode"]
                    if "automation_mode" in row.keys() and row["automation_mode"] in ("in_place_top150", "offline_playlist")
                    else "in_place_top150"
                ),
            )

    def save_profile(
        self,
        profile: UserProfileSettings,
        encrypted_oauth: str | None = None,
        encrypted_gemini: str | None = None,
    ) -> None:
        with self.db.get_connection() as conn:
            if not profile.enable_cloud_automation:
                conn.execute(
                    """
                    INSERT INTO user_profiles (
                        user_id, enable_cloud_automation, encrypted_oauth_token,
                        encrypted_gemini_key, preferred_block_size, target_playlist_id,
                        rotation_day, rotation_time, automation_mode, updated_at
                    ) VALUES (?, 0, NULL, NULL, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        enable_cloud_automation=0,
                        encrypted_oauth_token=NULL,
                        encrypted_gemini_key=NULL,
                        preferred_block_size=excluded.preferred_block_size,
                        target_playlist_id=excluded.target_playlist_id,
                        rotation_day=excluded.rotation_day,
                        rotation_time=excluded.rotation_time,
                        automation_mode=excluded.automation_mode,
                        updated_at=CURRENT_TIMESTAMP
                    """,
                    (
                        profile.user_id,
                        profile.preferred_block_size,
                        profile.target_playlist_id,
                        profile.rotation_day,
                        profile.rotation_time,
                        profile.automation_mode,
                    ),
                )
                conn.execute("DELETE FROM tracks")
                conn.execute("DELETE FROM playlists")
                conn.execute("DELETE FROM car_rotation_history")
                return

            conn.execute(
                """
                INSERT INTO user_profiles (
                    user_id, enable_cloud_automation, encrypted_oauth_token,
                    encrypted_gemini_key, preferred_block_size, target_playlist_id,
                    rotation_day, rotation_time, automation_mode, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    enable_cloud_automation=excluded.enable_cloud_automation,
                    encrypted_oauth_token=COALESCE(excluded.encrypted_oauth_token, user_profiles.encrypted_oauth_token),
                    encrypted_gemini_key=COALESCE(excluded.encrypted_gemini_key, user_profiles.encrypted_gemini_key),
                    preferred_block_size=excluded.preferred_block_size,
                    target_playlist_id=excluded.target_playlist_id,
                    rotation_day=excluded.rotation_day,
                    rotation_time=excluded.rotation_time,
                    automation_mode=excluded.automation_mode,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    profile.user_id,
                    int(profile.enable_cloud_automation),
                    encrypted_oauth,
                    encrypted_gemini,
                    profile.preferred_block_size,
                    profile.target_playlist_id,
                    profile.rotation_day,
                    profile.rotation_time,
                    profile.automation_mode,
                ),
            )

    def get_encrypted_tokens(self, user_id: str = "default") -> tuple[str | None, str | None]:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "SELECT encrypted_oauth_token, encrypted_gemini_key FROM user_profiles WHERE user_id = ?",
                (user_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None, None
            return row["encrypted_oauth_token"], row["encrypted_gemini_key"]
