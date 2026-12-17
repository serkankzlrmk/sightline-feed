"""Builds a tiny source DB with the same shape the sync reads from Sightline."""

import json
import sqlite3

import pytest

from app.db import connect, migrate

SOURCE_SCHEMA = """
CREATE TABLE reports (
    report_id INTEGER PRIMARY KEY, title TEXT, date TEXT, source TEXT, url TEXT,
    countries TEXT, themes TEXT, format_type TEXT, language TEXT, ingested_at TEXT
);
CREATE TABLE chunks (
    id INTEGER PRIMARY KEY, report_id INTEGER, chunk_index INTEGER,
    source_type TEXT, content TEXT
);
CREATE VIEW v_reports_dashboard AS
SELECT report_id, title, date AS published_at, source AS publisher, url, format_type, language,
       ingested_at
FROM reports;
"""


def report(report_id, **overrides):
    row = {
        "report_id": report_id,
        "title": f"Report {report_id}",
        "date": "2026-12-14",
        "source": "OCHA",
        "url": f"https://reliefweb.int/node/{report_id}",
        "countries": ["Sudan"],
        "themes": ["Health"],
        "ingested_at": "2026-12-15T06:00:00+00:00",
        "format_type": "Situation Report",
        "language": "en",
        "chunks": [("html", 0, "[REPORT: x | SOURCE: OCHA]\nFighting displaced 10,000 people.")],
    }
    row.update(overrides)
    return row


def write_source_db(path, reports):
    conn = sqlite3.connect(path)
    conn.executescript(SOURCE_SCHEMA)
    for r in reports:
        conn.execute(
            "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                r["report_id"],
                r["title"],
                r["date"],
                r["source"],
                r["url"],
                json.dumps(r["countries"]),
                json.dumps(r["themes"]),
                r["format_type"],
                r["language"],
                r["ingested_at"],
            ],
        )
        for source_type, index, content in r["chunks"]:
            conn.execute(
                "INSERT INTO chunks (report_id, chunk_index, source_type, content) "
                "VALUES (?, ?, ?, ?)",
                [r["report_id"], index, source_type, content],
            )
    conn.commit()
    conn.close()


@pytest.fixture
def feed(tmp_path):
    conn = connect(tmp_path / "feed.db")
    migrate(conn)
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def fresh_limits():
    """Rate limits live in memory; every test starts with none used."""
    from app import limits

    limits.reset()
    yield
    limits.reset()
