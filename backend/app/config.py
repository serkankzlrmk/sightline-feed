"""Settings, read from environment variables or the repo-root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_prefix="FEED_", extra="ignore"
    )

    # Feed's own database (summaries, votes, likes, sync log).
    db_path: Path = REPO_ROOT / "data" / "feed.db"
    # Source data from Sightline. Always opened read-only.
    source_db_path: Path = REPO_ROOT / "data" / "sightline-slim.db"
    # Origins allowed to call the API from a browser (the web client in dev).
    cors_origins: list[str] = ["http://localhost:5173"]
    # Secret for hashing device ids into voter hashes. Empty: a random one is
    # created once in voter_secret_path (keep that file out of backups you share).
    voter_secret: str = ""
    voter_secret_path: Path = REPO_ROOT / "data" / "voter-secret"

    @field_validator("db_path", "source_db_path", "voter_secret_path")
    @classmethod
    def _relative_to_repo_root(cls, value: Path) -> Path:
        """Relative paths in .env mean 'from the repo root', whatever the working dir."""
        return value if value.is_absolute() else REPO_ROOT / value


@lru_cache
def get_settings() -> Settings:
    return Settings()
