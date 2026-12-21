from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Meet Day"
    data_dir: Path = Path("./data")
    media_dir: Path | None = None
    port: int = 8093
    public_url: str = "http://localhost:8093"
    max_upload_mb: int = 400
    database_url: str | None = None
    score_sync_enabled: bool = True
    score_sync_hours: float = 24
    score_sync_meet_minutes: float = 30
    scoreking_base: str = "https://scoreking.com"
    scoreking_seasons: str = "2025-2026,2026-2027"
    scoreking_pause_seconds: float = 0.15

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.data_dir / 'meets.db'}"

    @property
    def media_root(self) -> Path:
        return self.media_dir or (self.data_dir / "media")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
