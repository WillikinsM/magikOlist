"""SQLite database connection and schema initialization with WAL mode."""

import sqlite3
from contextlib import contextmanager
from typing import Generator
from magikolist.core.config import settings
from magikolist.core.monitoring import logger


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

-- User profiles (used only when user opts into 24/7 cloud automation)
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY,
    enable_cloud_automation INTEGER DEFAULT 0,
    encrypted_oauth_token TEXT,
    encrypted_gemini_key TEXT,
    preferred_block_size INTEGER DEFAULT 150,
    target_playlist_id TEXT,
    rotation_day TEXT DEFAULT 'sun',
    rotation_time TEXT DEFAULT '03:00',
    automation_mode TEXT DEFAULT 'in_place_top150',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Cached playlists
CREATE TABLE IF NOT EXISTS playlists (
    playlist_id TEXT PRIMARY KEY,
    user_id TEXT DEFAULT 'default',
    title TEXT NOT NULL,
    description TEXT,
    track_count INTEGER DEFAULT 0,
    privacy TEXT DEFAULT 'PRIVATE',
    thumbnail_url TEXT,
    last_synced TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Cached tracks
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id TEXT NOT NULL,
    video_id TEXT NOT NULL,
    set_video_id TEXT,
    title TEXT NOT NULL,
    artists_json TEXT,
    album TEXT,
    duration_seconds INTEGER DEFAULT 0,
    duration_text TEXT,
    thumbnail_url TEXT,
    position INTEGER NOT NULL,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(playlist_id) REFERENCES playlists(playlist_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tracks_playlist ON tracks(playlist_id, position);
CREATE INDEX IF NOT EXISTS idx_tracks_video_id ON tracks(video_id);

-- Playlist snapshot backups (for 1-click restore / undo)
CREATE TABLE IF NOT EXISTS backups (
    snapshot_id TEXT PRIMARY KEY,
    playlist_id TEXT NOT NULL,
    playlist_title TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    track_count INTEGER NOT NULL,
    tracks_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_backups_playlist ON backups(playlist_id, created_at DESC);

-- Car rotation history (tracks which songs were recently included in car rotation)
CREATE TABLE IF NOT EXISTS car_rotation_history (
    video_id TEXT PRIMARY KEY,
    playlist_id TEXT NOT NULL,
    times_included INTEGER DEFAULT 1,
    last_included_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Car partitioned blocks record
CREATE TABLE IF NOT EXISTS car_blocks (
    block_id TEXT PRIMARY KEY,
    master_playlist_id TEXT NOT NULL,
    yt_playlist_id TEXT,
    block_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    track_count INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class DatabaseManager:
    """Manages SQLite connections and schema initialization."""

    def __init__(self, db_path=None):
        self.db_path = db_path or settings.database_path

    def init_db(self):
        """Initializes tables and WAL mode."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.get_connection() as conn:
            conn.executescript(SCHEMA_SQL)
            # Lightweight idempotent migrations for existing databases
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(user_profiles)").fetchall()}
            if "rotation_day" not in cols:
                conn.execute("ALTER TABLE user_profiles ADD COLUMN rotation_day TEXT DEFAULT 'sun'")
            if "rotation_time" not in cols:
                conn.execute("ALTER TABLE user_profiles ADD COLUMN rotation_time TEXT DEFAULT '03:00'")
            if "automation_mode" not in cols:
                conn.execute("ALTER TABLE user_profiles ADD COLUMN automation_mode TEXT DEFAULT 'in_place_top150'")
            conn.commit()
        logger.info("Initialized SQLite database with WAL mode", path=str(self.db_path))

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Provides a managed SQLite connection."""
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            check_same_thread=False,
            isolation_level=None,  # Autocommit mode handled by transactions
        )
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()


db_manager = DatabaseManager()
