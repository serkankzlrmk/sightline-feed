"""Settings, read from environment variables or the repo-root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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
    # Read the source without locks or its -wal/-shm files (a single read-only file mount).
    source_immutable: bool = False
    # Origins allowed to call the API from a browser (the web client in dev).
    cors_origins: list[str] = ["http://localhost:5173"]
    # Secret for hashing device ids into voter hashes. Empty: a random one is
    # created once in voter_secret_path (keep that file out of backups you share).
    voter_secret: str = ""
    voter_secret_path: Path = REPO_ROOT / "data" / "voter-secret"

    # AI summaries. "fake" makes deterministic local summaries (no network, no cost).
    llm_provider: Literal["fake", "gemini"] = "fake"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.8-flash"
    llm_timeout_seconds: float = 30
    # A capsule is ~100 tokens; thinking tokens are billed as output, so keep it low.
    # Flash models accept low/medium/high; flash-lite also accepts minimal.
    llm_max_output_tokens: int = 400
    llm_thinking: Literal["minimal", "low", "medium", "high"] = "low"
    # Caps: new generation stops when reached; stored summaries stay visible.
    llm_monthly_limit: int = 3000
    llm_hourly_limit: int = 120
    # Optional, for the cost column of the budget ledger (USD per million tokens).
    llm_price_in_per_m: float = 0
    llm_price_out_per_m: float = 0

    # Admin panel: a long random token (at least 32 characters); empty turns the panel off.
    admin_token: str = ""

    # Who may pass on the reader's address (x-feed-client-ip): our own web server.
    # In Docker the web server is another container, so add the Docker network range.
    trusted_proxies: list[str] = ["127.0.0.0/8", "::1/128"]

    @field_validator("db_path", "source_db_path", "voter_secret_path")
    @classmethod
    def _relative_to_repo_root(cls, value: Path) -> Path:
        """Relative paths in .env mean 'from the repo root', whatever the working dir."""
        return value if value.is_absolute() else REPO_ROOT / value


@lru_cache
def get_settings() -> Settings:
    return Settings()
