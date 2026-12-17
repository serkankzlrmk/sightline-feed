"""Reader feedback on AI key facts: only from readers who opened the report.

A verdict needs a source open by the same device at least MIN_READ earlier, so a
tap straight from the card does not count. Enough "wrong" verdicts pull the
summary into review: the card falls back to the report text until a person looks.
"""

import sqlite3
from datetime import UTC, datetime, timedelta

MIN_READ = timedelta(seconds=20)
PULL_AFTER_WRONG = 3  # and more wrong than correct
MAX_NOTE = 280


class VerdictError(Exception):
    """Reason the verdict was not taken: no_summary, open_source_first or too_soon."""


def _now() -> datetime:
    return datetime.now(UTC)


def record_open(conn: sqlite3.Connection, card_id: int, voter_hash: str) -> None:
    """Remember the first time this device opened the report (later opens change nothing)."""
    conn.execute(
        "INSERT OR IGNORE INTO source_opens (card_id, voter_hash, opened_at) VALUES (?, ?, ?)",
        [card_id, voter_hash, _now().strftime("%Y-%m-%dT%H:%M:%SZ")],
    )


def cast(
    conn: sqlite3.Connection,
    card_id: int,
    voter_hash: str,
    verdict: str,
    note: str | None = None,
) -> dict:
    summary = conn.execute(
        "SELECT id, version FROM summaries WHERE card_id = ? AND status = 'published'",
        [card_id],
    ).fetchone()
    if summary is None:
        raise VerdictError("no_summary")
    opened = conn.execute(
        "SELECT opened_at FROM source_opens WHERE card_id = ? AND voter_hash = ?",
        [card_id, voter_hash],
    ).fetchone()
    if opened is None:
        raise VerdictError("open_source_first")
    opened_at = datetime.strptime(opened[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    if _now() - opened_at < MIN_READ:
        raise VerdictError("too_soon")

    note = " ".join(note.split())[:MAX_NOTE] if note else None
    summary_id, version = summary[0], summary[1]
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """INSERT INTO verdicts (summary_id, summary_version, verdict, voter_hash, note)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (summary_id, summary_version, voter_hash)
               DO UPDATE SET verdict = excluded.verdict, note = excluded.note""",
            [summary_id, version, verdict, voter_hash, note or None],
        )
        wrong, correct = conn.execute(
            """SELECT COALESCE(SUM(verdict = 'wrong'), 0), COALESCE(SUM(verdict = 'correct'), 0)
               FROM verdicts WHERE summary_id = ? AND summary_version = ?""",
            [summary_id, version],
        ).fetchone()
        pulled = wrong >= PULL_AFTER_WRONG and wrong > correct
        if pulled:
            conn.execute(
                "UPDATE summaries SET status = 'in_review', updated_at = ? WHERE id = ?",
                [_now().strftime("%Y-%m-%dT%H:%M:%SZ"), summary_id],
            )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"verdict": verdict, "pulled": pulled}
