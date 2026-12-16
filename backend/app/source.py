"""Read-only access to the Sightline source database.

This is the only module that knows where source data lives. Later it becomes the
"source adapter" (local file, same-host read-only mount, or remote backup).
"""

import sqlite3
from pathlib import Path


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open the source DB read-only. Raises FileNotFoundError if it is missing."""
    if not path.is_file():
        raise FileNotFoundError(f"Source database not found: {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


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
