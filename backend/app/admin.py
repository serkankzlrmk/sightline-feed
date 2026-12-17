"""Admin tasks: review key facts readers flagged, send notifications, automatic switches."""

import json
import sqlite3
from datetime import UTC, datetime

from app import notify
from app.summaries import MAX_ATTEMPTS

SWITCHES = ("auto_digest", "auto_country_alerts")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- Flagged key facts --------------------------------------------------------------------


def flagged(conn: sqlite3.Connection) -> list[dict]:
    """Key facts pulled by readers, newest first, with the notes they left."""
    rows = conn.execute(
        """SELECT s.id, s.card_id, s.version, s.text, s.updated_at, c.title, c.publisher, c.url,
                  (SELECT COUNT(*) FROM verdicts v WHERE v.summary_id = s.id
                     AND v.summary_version = s.version AND v.verdict = 'correct') AS correct,
                  (SELECT COUNT(*) FROM verdicts v WHERE v.summary_id = s.id
                     AND v.summary_version = s.version AND v.verdict = 'wrong') AS wrong
           FROM summaries s JOIN cards c ON c.id = s.card_id
           WHERE s.status = 'in_review' ORDER BY s.updated_at DESC LIMIT 200"""
    ).fetchall()
    out = []
    for r in rows:
        notes = [
            n[0]
            for n in conn.execute(
                """SELECT note FROM verdicts WHERE summary_id = ? AND summary_version = ?
                   AND verdict = 'wrong' AND note IS NOT NULL ORDER BY created_at DESC""",
                [r["id"], r["version"]],
            )
        ]
        out.append(
            {
                "card_id": r["card_id"],
                "title": r["title"],
                "publisher": r["publisher"],
                "url": r["url"],
                "capsule": json.loads(r["text"]) if r["text"] else None,
                "correct": r["correct"],
                "wrong": r["wrong"],
                "notes": notes,
                "flagged_at": r["updated_at"],
            }
        )
    return out


def restore(conn: sqlite3.Connection, card_id: int) -> bool:
    """Put flagged key facts back as a new version, so earlier votes no longer count."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            """SELECT id, version, text, model FROM summaries
               WHERE card_id = ? AND status = 'in_review'""",
            [card_id],
        ).fetchone()
        if row is None:
            conn.execute("ROLLBACK")
            return False
        version = row["version"] + 1
        conn.execute(
            """UPDATE summaries SET status = 'published', version = ?, updated_at = ?
               WHERE id = ?""",
            [version, _now(), row["id"]],
        )
        conn.execute(
            """INSERT INTO summary_versions (summary_id, version, text, model, reason)
               VALUES (?, ?, ?, ?, 'admin_restore')""",
            [row["id"], version, row["text"], row["model"]],
        )
        conn.execute("COMMIT")
        return True
    except Exception:
        conn.execute("ROLLBACK")
        raise


def regenerate(conn: sqlite3.Connection, card_id: int) -> bool:
    """Delete the key facts and their history; the next reader who asks gets a fresh set."""
    conn.execute("BEGIN IMMEDIATE")
    conn.execute(
        """DELETE FROM summary_versions
           WHERE summary_id IN (SELECT id FROM summaries WHERE card_id = ?)""",
        [card_id],
    )
    deleted = conn.execute("DELETE FROM summaries WHERE card_id = ?", [card_id]).rowcount
    conn.execute("COMMIT")
    return bool(deleted)


def remove(conn: sqlite3.Connection, card_id: int) -> bool:
    """Hide the key facts for good: the card shows its excerpt only and never regenerates."""
    return bool(
        conn.execute(
            """UPDATE summaries SET status = 'failed', attempts = ?, error = 'removed by admin',
                   updated_at = ? WHERE card_id = ? AND status IN ('in_review', 'published')""",
            [MAX_ATTEMPTS, _now(), card_id],
        ).rowcount
    )


# ---- Notifications ------------------------------------------------------------------------


def create_notification(
    conn: sqlite3.Connection,
    *,
    kind: str,
    title: str,
    body: str,
    audience: str,
    country: str | None,
) -> dict:
    """Store the notification, try to send it, record the outcome."""
    note_id = conn.execute(
        """INSERT INTO notifications (kind, title, body, audience, country)
           VALUES (?, ?, ?, ?, ?)""",
        [kind, title, body, audience, country],
    ).lastrowid
    outcome = notify.send(title, body, audience, country)
    conn.execute(
        "UPDATE notifications SET status = ?, error = ?, sent_at = ? WHERE id = ?",
        [outcome.status, outcome.error, _now() if outcome.status == "sent" else None, note_id],
    )
    return get_notification(conn, note_id)


def get_notification(conn: sqlite3.Connection, note_id: int) -> dict:
    return dict(conn.execute("SELECT * FROM notifications WHERE id = ?", [note_id]).fetchone())


def list_notifications(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", [limit])
    return [dict(r) for r in rows]


# ---- Switches -----------------------------------------------------------------------------


def get_switches(conn: sqlite3.Connection) -> dict[str, bool]:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    stored = {r["key"]: r["value"] == "on" for r in rows}
    return {key: stored.get(key, False) for key in SWITCHES}


def set_switches(conn: sqlite3.Connection, values: dict[str, bool]) -> dict[str, bool]:
    for key, on in values.items():
        if key in SWITCHES:
            conn.execute(
                """INSERT INTO settings (key, value) VALUES (?, ?)
                   ON CONFLICT (key) DO UPDATE SET value = excluded.value""",
                [key, "on" if on else "off"],
            )
    return get_switches(conn)
