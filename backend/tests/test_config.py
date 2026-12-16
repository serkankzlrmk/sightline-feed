from pathlib import Path

from app.config import REPO_ROOT, Settings


def test_relative_paths_resolve_from_repo_root(monkeypatch):
    monkeypatch.setenv("FEED_SOURCE_DB_PATH", "data/other.db")
    assert Settings(_env_file=None).source_db_path == REPO_ROOT / "data" / "other.db"


def test_absolute_paths_are_kept(monkeypatch):
    monkeypatch.setenv("FEED_SOURCE_DB_PATH", "/tmp/x.db")
    assert Settings(_env_file=None).source_db_path == Path("/tmp/x.db")
