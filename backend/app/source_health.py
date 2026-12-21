"""Lazy source health checks and reader broken-link reports.

We never crawl publishers in the background. A card's source URL is checked with a single
lightweight HEAD request only when a summary fails or a reader reports a broken link, and at
most once per 24 hours per card.
"""

import sqlite3
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

CHECK_COOLDOWN = timedelta(hours=24)
HEAD_TIMEOUT_SECONDS = 3.0
USER_AGENT = "SightlineFeed/1.0 (+https://feed.sightlinehumanitarian.com)"

Checker = Callable[[str], bool | None]


def _now() -> datetime:
    return datetime.now(UTC)


def _fmt(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None


def check_url_removed(url: str, timeout: float = HEAD_TIMEOUT_SECONDS) -> bool | None:
    """Return True if the source explicitly returns 404/410, False if reachable, None if unsure."""
    if not url or urlsplit(url).scheme not in ("http", "https"):
        return None
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status in (404, 410)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            return True
        if 200 <= exc.code < 400:
            return False
        # 403/405/429/5xx: publisher may block HEAD or be temporarily busy; never mark removed.
        return None
    except Exception:
        return None


def lazy_check_source(
    conn: sqlite3.Connection,
    card_id: int,
    *,
    checker: Checker | None = None,
    now: datetime | None = None,
) -> str:
    """Verify a card's source URL on demand (at most once per CHECK_COOLDOWN).

    Returns the card's current source_status ('ok' or 'removed').
    """
    row = conn.execute(
        "SELECT url, source_status, source_checked_at FROM cards WHERE id = ?", [card_id]
    ).fetchone()
    if row is None:
        return "ok"
    if row["source_status"] == "removed":
        return "removed"

    moment = now or _now()
    last_checked = _parse(row["source_checked_at"])
    if last_checked is not None and moment - last_checked < CHECK_COOLDOWN:
        return row["source_status"]

    removed = (checker or check_url_removed)(row["url"])
    if removed is None:
        return row["source_status"]

    new_status = "removed" if removed else "ok"
    conn.execute(
        "UPDATE cards SET source_status = ?, source_checked_at = ? WHERE id = ?",
        [new_status, _fmt(moment), card_id],
    )
    return new_status


def report_broken(
    conn: sqlite3.Connection,
    card_id: int,
    voter_hash: str,
    *,
    checker: Checker | None = None,
    now: datetime | None = None,
) -> dict:
    """Record one reader's broken-link report (idempotent per device) and run a lazy check."""
    conn.execute(
        "INSERT OR IGNORE INTO broken_reports (card_id, voter_hash) VALUES (?, ?)",
        [card_id, voter_hash],
    )
    count = conn.execute(
        "SELECT COUNT(*) FROM broken_reports WHERE card_id = ?", [card_id]
    ).fetchone()[0]
    status = lazy_check_source(conn, card_id, checker=checker, now=now)
    return {"reported": True, "source_status": status, "report_count": count}
