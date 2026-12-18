import sqlite3

from fastapi.testclient import TestClient

from app import main
from app.db import migrations
from app.source import source_status


def make_source_db(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE reports (report_id INTEGER, date TEXT)")
    conn.execute(
        "CREATE VIEW v_reports_dashboard AS SELECT report_id, date AS published_at FROM reports"
    )
    conn.executemany("INSERT INTO reports VALUES (?, ?)", [(1, "2026-12-01"), (2, "2026-12-14")])
    conn.commit()
    conn.close()


def test_source_status_reads_counts(tmp_path):
    db = tmp_path / "source.db"
    make_source_db(db)
    assert source_status(db) == {"ok": True, "reports": 2, "newest_report": "2026-12-14"}


def test_source_status_missing_file(tmp_path):
    assert source_status(tmp_path / "nope.db") == {"ok": False, "error": "FileNotFoundError"}


def test_source_is_opened_read_only(tmp_path):
    from app.source import connect_readonly

    db = tmp_path / "source.db"
    make_source_db(db)
    with connect_readonly(db) as conn:
        try:
            conn.execute("INSERT INTO reports VALUES (3, '2026-12-15')")
        except sqlite3.OperationalError as exc:
            assert "readonly" in str(exc)
        else:
            raise AssertionError("write to source DB should fail")


def test_health_endpoint_degraded_without_source(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "source_db_path", tmp_path / "missing.db")
    monkeypatch.setattr(main.settings, "db_path", tmp_path / "feed.db")
    with TestClient(main.app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "degraded"


def test_startup_creates_feed_db(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    make_source_db(source)
    monkeypatch.setattr(main.settings, "source_db_path", source)
    monkeypatch.setattr(main.settings, "db_path", tmp_path / "feed.db")
    with TestClient(main.app) as client:
        body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["feed_db"] == {"ok": True, "schema_version": len(migrations()), "cards": 0}


def test_a_lone_wal_source_file_opens_with_immutable(tmp_path, monkeypatch):
    """On the server the source file is mounted alone and read only, without -wal/-shm."""
    import os

    from app.config import get_settings
    from app.source import connect_readonly

    db = tmp_path / "source.db"
    make_source_db(db)
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
    os.chmod(db, 0o444)
    os.chmod(tmp_path, 0o555)  # no way to create -shm next to it
    try:
        monkeypatch.setattr(get_settings(), "source_immutable", True)
        assert source_status(db)["reports"] == 2
        with connect_readonly(db) as conn:
            try:
                conn.execute("INSERT INTO reports VALUES (3, '2026-12-15')")
                raise AssertionError("write went through")
            except sqlite3.OperationalError as exc:
                assert "readonly" in str(exc)
    finally:
        os.chmod(tmp_path, 0o755)
