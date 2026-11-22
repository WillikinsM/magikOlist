"""Configuration settings for Magikolist."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings with environment variable overrides."""

    APP_NAME: str = "Magikolist"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"

    # Server binding
    HOST: str = "0.0.0.0"
    PORT: int = 8080

    # Storage paths
    DATA_DIR: Path = Field(default_factory=lambda: Path(os.getenv("MAGIKOLIST_DATA_DIR", "./data")))
    
    # Security & Encryption
    # Master secret key used for AES-256 key derivation (minimum 32 chars)
    SECRET_KEY: str = Field(
        default="magikolist-insecure-dev-secret-change-me-in-production-12345",
        description="Master encryption key for BYOK at-rest encryption",
    )
    CORS_ORIGINS: list[str] = ["*"]
    RATE_LIMIT_PER_MINUTE: int = 120

    # Default Music parameters
    DEFAULT_CAR_BLOCK_SIZE: int = 150
    DEFAULT_ROTATION_SIZE: int = 150
    BATCH_CHUNK_SIZE: int = 50

    # Polite YouTube Music API Pacing & Rate-Limit Backoff
    YT_MUTATION_DELAY_MIN_SEC: float = 0.25
    YT_MUTATION_DELAY_MAX_SEC: float = 0.55
    YT_MAX_RETRIES: int = 4
    YT_BACKOFF_BASE_SEC: float = 2.0

    # Optional default Gemini API Key (if provided at server level, users can still BYOK)
    DEFAULT_GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Google OAuth 2.0 Device Flow (create a free "TVs and Limited Input devices" client in Google Cloud Console)
    YTMUSIC_CLIENT_ID: str | None = None
    YTMUSIC_CLIENT_SECRET: str | None = None

    # Scheduled Background Automation (opt-in)
    ENABLE_SCHEDULER: bool = True
    ROTATION_CRON_DAY_OF_WEEK: str = "sun"
    ROTATION_CRON_HOUR: int = 3
    ROTATION_CRON_MINUTE: int = 0

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True

    @property
    def database_path(self) -> Path:
        """Returns SQLite database file path."""
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return self.DATA_DIR / "magikolist.db"

    @property
    def backups_dir(self) -> Path:
        """Returns directory path for playlist snapshot backups."""
        backups = self.DATA_DIR / "backups"
        backups.mkdir(parents=True, exist_ok=True)
        return backups


settings = Settings()
