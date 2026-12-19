import sqlite3

import pytest

from app.db import connect, migrate, migrations


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "feed.db")
    migrate(c)
    yield c
    c.close()


def add_card(conn, source="reliefweb", source_id="1", **fields):
    cols = {"source": source, "source_id": source_id, "title": "A report", **fields}
    names = ", ".join(cols)
    marks = ", ".join("?" * len(cols))
    return conn.execute(
        f"INSERT INTO cards ({names}) VALUES ({marks})", list(cols.values())
    ).lastrowid


def test_migrate_sets_version_and_is_idempotent(tmp_path):
    c = connect(tmp_path / "feed.db")
    latest = len(migrations())
    assert migrate(c) == latest
    assert migrate(c) == latest
    assert c.execute("PRAGMA user_version").fetchone()[0] == latest


def test_connection_settings(conn):
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_expected_tables_exist(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "cards",
        "card_countries",
        "summaries",
        "summary_versions",
        "verdicts",
        "likes",
        "card_daily_stats",
        "feedback",
        "sync_runs",
        "budget_ledger",
    } <= tables


def test_card_unique_per_source(conn):
    add_card(conn, source_id="42")
    add_card(conn, source="other", source_id="42")  # same ID, different source: fine
    with pytest.raises(sqlite3.IntegrityError):
        add_card(conn, source_id="42")


def test_card_check_constraints(conn):
    with pytest.raises(sqlite3.IntegrityError):
        add_card(conn, trust_label="maybe")
    with pytest.raises(sqlite3.IntegrityError):
        add_card(conn, license_policy="anything")


def test_one_summary_per_card(conn):
    card = add_card(conn)
    conn.execute("INSERT INTO summaries (card_id, status) VALUES (?, 'generating')", [card])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO summaries (card_id, status) VALUES (?, 'generating')", [card])


def test_one_vote_per_voter_per_version(conn):
    card = add_card(conn)
    summary = conn.execute(
        "INSERT INTO summaries (card_id, status) VALUES (?, 'published')", [card]
    ).lastrowid
    vote = (
        "INSERT INTO verdicts (summary_id, summary_version, verdict, voter_hash) VALUES (?,?,?,?)"
    )
    conn.execute(vote, [summary, 1, "wrong", "v1"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(vote, [summary, 1, "correct", "v1"])
    conn.execute(vote, [summary, 2, "correct", "v1"])  # a new version can be voted on again


def test_one_like_per_voter(conn):
    card = add_card(conn)
    conn.execute("INSERT INTO likes (card_id, voter_hash) VALUES (?, 'v1')", [card])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO likes (card_id, voter_hash) VALUES (?, 'v1')", [card])


def test_deleting_card_cascades(conn):
    card = add_card(conn)
    conn.execute("INSERT INTO card_countries (card_id, name) VALUES (?, 'Sudan')", [card])
    conn.execute("INSERT INTO likes (card_id, voter_hash) VALUES (?, 'v1')", [card])
    conn.execute("DELETE FROM cards WHERE id = ?", [card])
    assert conn.execute("SELECT COUNT(*) FROM card_countries").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM likes").fetchone()[0] == 0


def test_iso3_must_be_three_letters(conn):
    card = add_card(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO card_countries (card_id, name, iso3) VALUES (?, 'Sudan', 'SD')", [card]
        )


def test_feedback_length_limit(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO feedback (kind, message) VALUES ('bug', ?)", ["x" * 2001])


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    bad = tmp_path / "migrations"
    bad.mkdir()
    (bad / "001_ok.sql").write_text("CREATE TABLE a (x INTEGER);")
    (bad / "002_bad.sql").write_text("CREATE TABLE b (x INTEGER); THIS IS NOT SQL;")
    monkeypatch.setattr("app.db.MIGRATIONS_DIR", bad)
    c = connect(tmp_path / "feed.db")
    with pytest.raises(sqlite3.OperationalError):
        migrate(c)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 1
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"a"}


def test_a_connection_can_be_used_from_another_thread(tmp_path):
    """FastAPI can open a request's connection and run the endpoint in different threads."""
    import threading

    from app.db import connect

    conn = connect(tmp_path / "feed.db")
    result = {}
    worker = threading.Thread(
        target=lambda: result.update(v=conn.execute("SELECT 1").fetchone()[0])
    )
    worker.start()
    worker.join()
    conn.close()
    assert result == {"v": 1}
