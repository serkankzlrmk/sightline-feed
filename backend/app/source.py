"""Read-only access to the Sightline source database.

This is the only module that knows how source data is laid out. Later it becomes the
"source adapter" (local file, same-host read-only mount, or remote backup).
"""

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# What the sync relies on. If any of it disappears, sync stops instead of guessing.
CONTRACT: dict[str, set[str]] = {
    "v_reports_dashboard": {
        "report_id",
        "title",
        "published_at",
        "publisher",
        "url",
        "format_type",
        "language",
        "ingested_at",
    },
    "reports": {"report_id", "countries", "themes"},
    "chunks": {"report_id", "chunk_index", "source_type", "content"},
}


class SourceSchemaError(RuntimeError):
    """The source DB no longer has the tables/columns the sync depends on."""


@dataclass(frozen=True)
class SourceReport:
    report_id: int
    title: str
    published_at: str | None
    publisher: str | None
    url: str | None
    format_type: str | None
    language: str | None
    countries: tuple[str, ...]
    themes: tuple[str, ...]
    lead_text: str | None  # first text chunk (HTML body preferred over PDF)
    ingested_at: str | None = None  # when the report reached the source


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open the source DB read-only. Raises FileNotFoundError if it is missing.

    With source_immutable on, SQLite neither locks nor looks for the -wal/-shm files. That is
    what lets the server mount the database file alone, read only, without its neighbours.
    Changes still in the source's write-ahead log show up once the source checkpoints them.
    """
    from app.config import get_settings  # late: tests change settings per test

    if not path.is_file():
        raise FileNotFoundError(f"Source database not found: {path}")
    flags = "mode=ro&immutable=1" if get_settings().source_immutable else "mode=ro"
    conn = sqlite3.connect(f"file:{path}?{flags}", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def check_contract(conn: sqlite3.Connection) -> None:
    problems = []
    for name, needed in CONTRACT.items():
        have = {row[1] for row in conn.execute(f"PRAGMA table_info({name})")}
        if not have:
            problems.append(f"{name}: missing")
        elif missing := needed - have:
            problems.append(f"{name}: missing columns {sorted(missing)}")
    if problems:
        raise SourceSchemaError("; ".join(problems))


def iter_reports(conn: sqlite3.Connection) -> Iterator[SourceReport]:
    rows = conn.execute(
        """
        SELECT d.report_id, d.title, d.published_at, d.publisher, d.url, d.format_type,
               d.language, d.ingested_at, r.countries, r.themes,
               (SELECT c.content FROM chunks c
                 WHERE c.report_id = d.report_id
                 ORDER BY (c.source_type = 'html') DESC, c.chunk_index
                 LIMIT 1) AS lead_text
        FROM v_reports_dashboard d
        JOIN reports r ON r.report_id = d.report_id
        ORDER BY d.report_id
        """
    )
    for row in rows:
        yield SourceReport(
            report_id=row["report_id"],
            title=row["title"],
            published_at=row["published_at"] or None,
            publisher=row["publisher"] or None,
            url=row["url"] or None,
            format_type=row["format_type"] or None,
            language=row["language"] or None,
            countries=_parse_list(row["countries"]),
            themes=_parse_list(row["themes"]),
            lead_text=row["lead_text"],
            ingested_at=row["ingested_at"] or None,
        )


def _parse_list(raw: str | None) -> tuple[str, ...]:
    try:
        values = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        return ()
    return tuple(dict.fromkeys(v.strip() for v in values if isinstance(v, str) and v.strip()))


def newest_ingested_at(conn: sqlite3.Connection) -> str | None:
    """When the newest report entered the source: the honest 'data as of' time."""
    return conn.execute("SELECT MAX(ingested_at) FROM v_reports_dashboard").fetchone()[0]


def source_status(path: Path) -> dict:
    """Small summary of the source DB, used by the health check."""
    try:
        with connect_readonly(path) as conn:
            count, newest = conn.execute(
                "SELECT COUNT(*), MAX(published_at) FROM v_reports_dashboard"
            ).fetchone()
    except (FileNotFoundError, sqlite3.Error) as exc:
        return {"ok": False, "error": type(exc).__name__}
    return {"ok": True, "reports": count, "newest_report": newest}
