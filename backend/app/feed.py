"""Feed queries: chronological cards, keyset (cursor) paging, country filter."""

import base64
import binascii
import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

DEFAULT_LIMIT = 20
MAX_LIMIT = 50


class InvalidCursor(ValueError):
    pass


@dataclass(frozen=True)
class Cursor:
    """Position after the last card of a page: (published_at, id), newest first."""

    published_at: str
    card_id: int

    def encode(self) -> str:
        raw = f"{self.published_at}|{self.card_id}".encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @classmethod
    def decode(cls, value: str) -> "Cursor":
        try:
            raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
            published_at, card_id = raw.rsplit("|", 1)
            return cls(published_at, int(card_id))
        except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
            raise InvalidCursor(value) from exc


CARD_COLUMNS = """
    c.id, c.title, c.url, c.publisher, c.published_at, c.format_type, c.language,
    c.quote, c.trust_label, c.license_policy, c.event_id, c.event_name, c.added_at,
    c.source_status,
    (SELECT COUNT(*) FROM likes l WHERE l.card_id = c.id) AS like_count,
    (SELECT s.text FROM summaries s WHERE s.card_id = c.id AND s.status = 'published')
        AS summary_text
"""


# The report's publication day in UTC. published_at may be a bare date or a timestamp with an
# offset; date() normalises both to YYYY-MM-DD in UTC, and anything it cannot read falls back
# to its first ten characters. Reports without a date never match a date filter.
PUBLISHED_DAY = "COALESCE(date(c.published_at), substr(c.published_at, 1, 10), '')"


def list_cards(
    conn: sqlite3.Connection,
    *,
    countries: list[str] | None = None,
    themes: list[str] | None = None,
    since: str | None = None,
    before: str | None = None,
    added_since: str | None = None,
    cursor: Cursor | None = None,
    limit: int = DEFAULT_LIMIT,
) -> tuple[list[dict], Cursor | None]:
    """One page of cards, newest first. Returns (cards, cursor for the next page or None).

    since / before: YYYY-MM-DD bounds on the report's own UTC publication day
    (since inclusive, before exclusive). added_since: when the report reached us.
    """
    limit = max(1, min(limit, MAX_LIMIT))
    where, params = ["c.hidden = 0"], []
    if countries:
        marks = ", ".join("?" * len(countries))
        where.append(
            "EXISTS (SELECT 1 FROM card_countries cc "
            f"WHERE cc.card_id = c.id AND cc.iso3 IN ({marks}))"
        )
        params += countries
    if themes:
        marks = ", ".join("?" * len(themes))
        where.append(
            "EXISTS (SELECT 1 FROM card_themes ct "
            f"WHERE ct.card_id = c.id AND ct.name IN ({marks}))"
        )
        params += themes
    if since:
        where.append(f"{PUBLISHED_DAY} >= ?")
        params.append(since)
    if before:
        where.append(f"{PUBLISHED_DAY} < ?")
        params.append(before)
    if added_since:
        where.append("c.added_at >= ?")
        params.append(added_since)
    if cursor:
        where.append(
            "(COALESCE(c.published_at, '') < ? OR (COALESCE(c.published_at, '') = ? AND c.id < ?))"
        )
        params += [cursor.published_at, cursor.published_at, cursor.card_id]
    sql = f"SELECT {CARD_COLUMNS} FROM cards c"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY COALESCE(c.published_at, '') DESC, c.id DESC LIMIT ?"
    rows = conn.execute(sql, [*params, limit + 1]).fetchall()

    has_more = len(rows) > limit
    rows = rows[:limit]
    cards = _with_countries(conn, [dict(r) for r in rows])
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = Cursor(last["published_at"] or "", last["id"])
    return [to_public(c) for c in cards], next_cursor


def get_card(conn: sqlite3.Connection, card_id: int) -> dict | None:
    row = conn.execute(f"SELECT {CARD_COLUMNS} FROM cards c WHERE c.id = ?", [card_id]).fetchone()
    if row is None:
        return None
    return to_public(_with_countries(conn, [dict(row)])[0])


def get_cards(conn: sqlite3.Connection, card_ids: list[int]) -> list[dict]:
    """Cards in the order asked for; ids that no longer exist are skipped."""
    if not card_ids:
        return []
    marks = ",".join("?" * len(card_ids))
    rows = conn.execute(f"SELECT {CARD_COLUMNS} FROM cards c WHERE c.id IN ({marks})", card_ids)
    found = {row["id"]: dict(row) for row in rows}
    ordered = [found[i] for i in card_ids if i in found]
    return [to_public(card) for card in _with_countries(conn, ordered)]


def get_source_url(conn: sqlite3.Connection, card_id: int) -> str | None:
    row = conn.execute("SELECT url FROM cards WHERE id = ?", [card_id]).fetchone()
    return row["url"] if row else None


def freshness(conn: sqlite3.Connection) -> dict:
    """For the 'Updated X ago' banner.

    data_as_of: when the newest report entered the source (what the banner shows).
    synced_at: when Feed last copied data. Both None if no sync has succeeded yet.
    """
    row = conn.execute(
        "SELECT finished_at, source_newest_at FROM sync_runs "
        "WHERE status = 'ok' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return {"data_as_of": None, "synced_at": None}
    return {"data_as_of": row["source_newest_at"], "synced_at": row["finished_at"]}


def filter_options(conn: sqlite3.Connection, countries: list[str] | None = None) -> dict:
    """Countries and themes that actually have cards, with counts, for the filter panel.

    With countries (ISO3), themes are counted only over cards in those countries, so the
    panel never offers a theme that would return nothing.
    """
    all_countries = conn.execute(
        """SELECT cc.iso3, MIN(cc.name) AS name, COUNT(DISTINCT cc.card_id) AS count
           FROM card_countries cc JOIN cards c ON c.id = cc.card_id
           WHERE cc.iso3 IS NOT NULL AND c.hidden = 0
           GROUP BY cc.iso3 ORDER BY name"""
    ).fetchall()
    where, params = "WHERE c.hidden = 0", []
    if countries:
        marks = ", ".join("?" * len(countries))
        where += (
            " AND EXISTS (SELECT 1 FROM card_countries cc "
            f"WHERE cc.card_id = ct.card_id AND cc.iso3 IN ({marks}))"
        )
        params = countries
    themes = conn.execute(
        f"""SELECT ct.name, COUNT(*) AS count
            FROM card_themes ct JOIN cards c ON c.id = ct.card_id {where}
            GROUP BY ct.name ORDER BY count DESC, ct.name""",
        params,
    ).fetchall()
    return {"countries": [dict(r) for r in all_countries], "themes": [dict(r) for r in themes]}


def count_metric(conn: sqlite3.Connection, card_id: int, metric: str) -> None:
    conn.execute(
        """INSERT INTO card_daily_stats (card_id, day, metric, count)
           VALUES (?, strftime('%Y-%m-%d', 'now'), ?, 1)
           ON CONFLICT (card_id, day, metric) DO UPDATE SET count = count + 1""",
        [card_id, metric],
    )


def summary_allowed(conn: sqlite3.Connection, card_id: int) -> bool | None:
    """None if the card does not exist; False if its licence forbids summaries."""
    row = conn.execute("SELECT license_policy FROM cards WHERE id = ?", [card_id]).fetchone()
    return None if row is None else row["license_policy"] != "link_only"


def card_exists(conn: sqlite3.Connection, card_id: int) -> bool:
    return conn.execute("SELECT 1 FROM cards WHERE id = ?", [card_id]).fetchone() is not None


def set_like(conn: sqlite3.Connection, card_id: int, voter_hash: str, liked: bool) -> int:
    """Like or unlike (idempotent). Returns the card's like count afterwards."""
    if liked:
        conn.execute(
            "INSERT OR IGNORE INTO likes (card_id, voter_hash) VALUES (?, ?)", [card_id, voter_hash]
        )
    else:
        conn.execute(
            "DELETE FROM likes WHERE card_id = ? AND voter_hash = ?", [card_id, voter_hash]
        )
    return conn.execute("SELECT COUNT(*) FROM likes WHERE card_id = ?", [card_id]).fetchone()[0]


def _with_countries(conn: sqlite3.Connection, cards: list[dict]) -> list[dict]:
    if not cards:
        return cards
    by_id = {c["id"]: c for c in cards}
    for c in cards:
        c["countries"] = []
        c["themes"] = []
    marks = ", ".join("?" * len(by_id))
    for row in conn.execute(
        f"SELECT card_id, name, iso3 FROM card_countries WHERE card_id IN ({marks}) ORDER BY rowid",
        list(by_id),
    ):
        by_id[row["card_id"]]["countries"].append({"name": row["name"], "iso3": row["iso3"]})
    for row in conn.execute(
        f"SELECT card_id, name FROM card_themes WHERE card_id IN ({marks}) ORDER BY rowid",
        list(by_id),
    ):
        by_id[row["card_id"]]["themes"].append(row["name"])
    return cards


def to_public(card: dict) -> dict:
    """Shape a card for the API. The official link goes through /r/{id} so clicks are counted."""
    link_only = card["license_policy"] == "link_only"
    return {
        "id": card["id"],
        "title": card["title"],
        "publisher": card["publisher"],
        "published_at": card["published_at"],
        "format_type": card["format_type"],
        "language": card["language"],
        "countries": card["countries"],
        "themes": card["themes"],
        "event": (
            {"id": card["event_id"], "name": card["event_name"]} if card["event_id"] else None
        ),
        "quote": None if link_only else card["quote"],
        "trust_label": card["trust_label"],
        "license_policy": card["license_policy"],
        "summary_available": not link_only,
        # Stored capsule, when one was already generated: shown at once, no extra request.
        "summary": (
            json.loads(card["summary_text"]) if card["summary_text"] and not link_only else None
        ),
        "like_count": card["like_count"],
        "source_url": card["url"],
        "source_redirect": f"/r/{card['id']}",
        "source_status": card.get("source_status", "ok"),
        "added_at": card["added_at"],
    }


# ---- Today -------------------------------------------------------------------------------

# The source ingests once a day, so "today" is the last day and a bit: the strip must not
# vanish in the hour between the next ingest and the sync that picks it up.
TODAY_WINDOW = timedelta(hours=26)
TODAY_TOP_COUNTRIES = 3


def today_cutoff(now: datetime | None = None) -> str:
    moment = (now or datetime.now(UTC)) - TODAY_WINDOW
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def today(conn: sqlite3.Connection, now: datetime | None = None, after: str | None = None) -> dict:
    """How many reports arrived in the last day, and the countries with the most of them.

    after: a UTC stamp (the reader's last visit, or the newest card they already have);
    after_count says how many arrived since then, for the in-app "new reports" notice.
    """
    cutoff = today_cutoff(now)
    count, newest = conn.execute(
        "SELECT COUNT(*), MAX(added_at) FROM cards WHERE hidden = 0 AND added_at >= ?", [cutoff]
    ).fetchone()
    top = conn.execute(
        """SELECT cc.iso3, MIN(cc.name) AS name, COUNT(DISTINCT c.id) AS n
           FROM cards c JOIN card_countries cc ON cc.card_id = c.id
           WHERE c.hidden = 0 AND c.added_at >= ? AND cc.iso3 IS NOT NULL
           GROUP BY cc.iso3 ORDER BY n DESC, name LIMIT ?""",
        [cutoff, TODAY_TOP_COUNTRIES],
    ).fetchall()
    after_count = None
    if after:
        after_count = conn.execute(
            "SELECT COUNT(*) FROM cards WHERE hidden = 0 AND added_at > ?", [after]
        ).fetchone()[0]
    return {
        "count": count,
        "after_count": after_count,
        "since": cutoff,
        "newest_added_at": newest,
        "countries": [{"iso3": r["iso3"], "name": r["name"], "count": r["n"]} for r in top],
    }
