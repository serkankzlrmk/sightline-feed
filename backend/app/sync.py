"""Sync job: copy source reports into Feed's own DB as cards.

Idempotent: running it twice changes nothing the second time. Cards are never deleted
here, so they outlive the source's retention window.

Run: uv run python -m app.sync
"""

import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.config import get_settings
from app.countries import to_iso3
from app.db import connect, migrate
from app.source import (
    SourceReport,
    check_contract,
    connect_readonly,
    iter_reports,
    newest_ingested_at,
)

SOURCE = "reliefweb"
QUOTE_MAX_CHARS = 480

# Publishers whose terms are non-commercial: title + link only until terms are checked.
LINK_ONLY_PUBLISHERS = {"acled", "calp network", "the calp network"}

# Source language codes that mean "unknown".
UNKNOWN_LANGUAGES = {"", "ot", "und"}

_HEADER = re.compile(r"^\[[^\]]*\]\s*")  # Sightline prefixes chunks with "[REPORT: ... ]"
_SPACES = re.compile(r"\s+")

# Form headings that open IFRC DREF / emergency appeal documents. Only stripped from the
# very start of the text; what follows stays word for word.
_FORM_HEADINGS = re.compile(
    r"^(?:"
    r"[A-Z]\.\s+SITUATION ANALYSIS"
    r"|Description of the (?:Event|Crisis)"
    r"|Date(?: of event| when the trigger was met)\s+\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|What happened, where and when\?"
    r"|Scenario analysis"
    r"|When and where is the hazard expected to happen\?"
    r"|Situation Update"
    r"|Sources for data marked as Other\b.{0,80}?\bDescription"
    r")\s*",
    re.IGNORECASE,
)


def strip_form_headings(text: str) -> str:
    while True:
        stripped = _FORM_HEADINGS.sub("", text, count=1)
        if stripped == text:
            return text
        text = stripped


@dataclass
class SyncResult:
    run_id: int
    seen: int = 0
    inserted: int = 0
    updated: int = 0
    source_newest_at: str | None = None


def make_quote(text: str | None, max_chars: int = QUOTE_MAX_CHARS) -> str | None:
    """A short, unmodified excerpt: whole sentences when possible, never mid-word."""
    if not text:
        return None
    text = _SPACES.sub(" ", _HEADER.sub("", text.strip())).strip()
    text = strip_form_headings(text)
    if not text:
        return None
    if len(text) <= max_chars:
        return text
    window = text[: max_chars + 1]
    sentence_end = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if sentence_end >= max_chars // 2:
        return window[: sentence_end + 1]
    return window[: window.rfind(" ")].rstrip(",;:") + "…"


def license_policy(publisher: str | None) -> str:
    return "link_only" if (publisher or "").strip().lower() in LINK_ONLY_PUBLISHERS else "full"


def card_fields(report: SourceReport) -> dict:
    policy = license_policy(report.publisher)
    language = (report.language or "").strip().lower()
    language = None if language in UNKNOWN_LANGUAGES else language
    return {
        "title": report.title,
        "url": report.url,
        "publisher": report.publisher,
        "published_at": report.published_at,
        "format_type": report.format_type,
        "language": language,
        "language_origin": "source" if language else None,
        "quote": None if policy == "link_only" else make_quote(report.lead_text),
        "license_policy": policy,
    }


def utc_stamp(value: str | None) -> str | None:
    """'2026-12-15T06:05:23.4+00:00' -> '2026-12-15T06:05:23Z'; None if unreadable."""
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


FIELDS = [
    "title",
    "url",
    "publisher",
    "published_at",
    "format_type",
    "language",
    "language_origin",
    "quote",
    "license_policy",
]


def sync(feed: sqlite3.Connection, source_path: Path) -> SyncResult:
    run_id = feed.execute(
        "INSERT INTO sync_runs (source, status) VALUES (?, 'running')", [SOURCE]
    ).lastrowid
    result = SyncResult(run_id=run_id)
    try:
        with connect_readonly(source_path) as src:
            check_contract(src)
            reports = list(iter_reports(src))
            result.source_newest_at = newest_ingested_at(src)
        _apply(feed, reports, result)
    except Exception as exc:
        _finish(feed, result, "failed", error=f"{type(exc).__name__}: {exc}"[:500])
        raise
    _finish(feed, result, "ok")
    return result


def _apply(feed: sqlite3.Connection, reports: list[SourceReport], result: SyncResult) -> None:
    existing = _load_existing(feed)
    columns = ", ".join(FIELDS)
    feed.execute("BEGIN")
    try:
        for report in reports:
            result.seen += 1
            source_id = str(report.report_id)
            fields = card_fields(report)
            values = tuple(fields[f] for f in FIELDS)
            countries = tuple((name, to_iso3(name)) for name in report.countries)
            themes = report.themes
            current = existing.get(source_id)
            if current is None:
                card_id = feed.execute(
                    f"INSERT INTO cards (source, source_id, added_at, {columns}) "
                    f"VALUES (?, ?, ?, {', '.join('?' * len(FIELDS))})",
                    [SOURCE, source_id, utc_stamp(report.ingested_at), *values],
                ).lastrowid
                _write_related(feed, card_id, countries, themes)
                result.inserted += 1
            elif current[4] is None and (added := utc_stamp(report.ingested_at)):
                # Cards from before added_at existed: fill it in once, never move it later.
                feed.execute("UPDATE cards SET added_at = ? WHERE id = ?", [added, current[0]])
            if current is not None and current[1:4] != (values, countries, themes):
                card_id = current[0]
                assignments = ", ".join(f"{f} = ?" for f in FIELDS)
                feed.execute(
                    f"UPDATE cards SET {assignments}, "
                    "updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                    [*values, card_id],
                )
                feed.execute("DELETE FROM card_countries WHERE card_id = ?", [card_id])
                feed.execute("DELETE FROM card_themes WHERE card_id = ?", [card_id])
                _write_related(feed, card_id, countries, themes)
                result.updated += 1
        feed.execute("COMMIT")
    except Exception:
        feed.execute("ROLLBACK")
        raise


def _load_existing(
    feed: sqlite3.Connection,
) -> dict[str, tuple[int, tuple, tuple, tuple, str | None]]:
    countries: dict[int, list] = {}
    for row in feed.execute("SELECT card_id, name, iso3 FROM card_countries ORDER BY rowid"):
        countries.setdefault(row[0], []).append((row[1], row[2]))
    themes: dict[int, list] = {}
    for row in feed.execute("SELECT card_id, name FROM card_themes ORDER BY rowid"):
        themes.setdefault(row[0], []).append(row[1])
    existing = {}
    for row in feed.execute(
        f"SELECT id, source_id, added_at, {', '.join(FIELDS)} FROM cards WHERE source = ?",
        [SOURCE],
    ):
        card_id = row[0]
        existing[row[1]] = (
            card_id,
            tuple(row[3:]),
            tuple(countries.get(card_id, [])),
            tuple(themes.get(card_id, [])),
            row[2],
        )
    return existing


def _write_related(feed: sqlite3.Connection, card_id: int, countries: tuple, themes: tuple) -> None:
    feed.executemany(
        "INSERT INTO card_countries (card_id, name, iso3) VALUES (?, ?, ?)",
        [(card_id, name, iso3) for name, iso3 in countries],
    )
    feed.executemany(
        "INSERT INTO card_themes (card_id, name) VALUES (?, ?)",
        [(card_id, name) for name in themes],
    )


def _finish(
    feed: sqlite3.Connection, result: SyncResult, status: str, error: str | None = None
) -> None:
    feed.execute(
        """UPDATE sync_runs SET status = ?, error = ?, rows_seen = ?, rows_inserted = ?,
           rows_updated = ?, source_newest_at = ?,
           finished_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?""",
        [
            status,
            error,
            result.seen,
            result.inserted,
            result.updated,
            result.source_newest_at,
            result.run_id,
        ],
    )


def main() -> int:
    settings = get_settings()
    feed = connect(settings.db_path)
    migrate(feed)
    try:
        r = sync(feed, settings.source_db_path)
    except Exception as exc:
        print(f"Sync failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        feed.close()
    print(f"Sync ok: {r.seen} seen, {r.inserted} inserted, {r.updated} updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
