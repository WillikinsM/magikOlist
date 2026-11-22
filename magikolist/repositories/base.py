"""Abstract repository interfaces following the Repository Pattern."""

from abc import ABC, abstractmethod
from magikolist.db.models import (
    PlaylistDetail,
    PlaylistSummary,
    Track,
    BackupSnapshot,
    UserProfileSettings,
)


class IPlaylistRepository(ABC):
    @abstractmethod
    def save_playlist(self, playlist: PlaylistDetail, user_id: str = "default") -> None:
        pass

    @abstractmethod
    def get_playlist(self, playlist_id: str) -> PlaylistDetail | None:
        pass

    @abstractmethod
    def list_playlists(self, user_id: str = "default") -> list[PlaylistSummary]:
        pass

    @abstractmethod
    def delete_playlist(self, playlist_id: str) -> None:
        pass


class ITrackRepository(ABC):
    @abstractmethod
    def save_tracks(self, playlist_id: str, tracks: list[Track]) -> None:
        pass

    @abstractmethod
    def get_tracks(self, playlist_id: str) -> list[Track]:
        pass

    @abstractmethod
    def get_car_rotation_candidates(self, playlist_id: str, limit: int = 150) -> list[Track]:
        pass

    @abstractmethod
    def mark_tracks_in_rotation(self, playlist_id: str, video_ids: list[str]) -> None:
        pass


class IBackupRepository(ABC):
    @abstractmethod
    def create_snapshot(self, snapshot: BackupSnapshot) -> None:
        pass

    @abstractmethod
    def get_snapshot(self, snapshot_id: str) -> BackupSnapshot | None:
        pass

    @abstractmethod
    def list_snapshots(self, playlist_id: str, limit: int = 10) -> list[BackupSnapshot]:
        pass


class IUserProfileRepository(ABC):
    @abstractmethod
    def get_profile(self, user_id: str = "default") -> UserProfileSettings:
        pass

    @abstractmethod
    def save_profile(self, profile: UserProfileSettings, encrypted_oauth: str | None = None, encrypted_gemini: str | None = None) -> None:
        pass

    @abstractmethod
    def get_encrypted_tokens(self, user_id: str = "default") -> tuple[str | None, str | None]:
        pass
