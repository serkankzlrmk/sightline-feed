"""AI summaries as "capsules": a few labeled one-liners, generated once per card.

Flow: the first request for a card claims a row in `summaries` (status 'generating');
concurrent requests see that row and wait. The model's answer is checked (every number
must appear in the source text) before it is published. Failures are stored honestly
and retried a bounded number of times. Monthly and hourly caps stop new generation;
stored summaries stay visible.
"""

import json
import re
import sqlite3
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from app.config import Settings
from app.source import connect_readonly

FIELDS = ("what", "who", "response", "impact")
MAX_FIELD_WORDS = 30
SOURCE_WORDS = 1500
MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=2)  # a 'generating' row older than this was abandoned

_HEADER = re.compile(r"^\[[^\]]*\]\s*")
_NUMBER = re.compile(r"\d(?:[\d,.\s]*\d)?")

SYSTEM_PROMPT = """You summarize one humanitarian report for a news feed.
Return JSON with these fields, each ONE short line in plain English (max 20 words):
- what: what happened, where and when.
- who: who is affected and which organizations are responding.
- response: what is being done or asked for.
- impact: the key figures (people, funding, casualties, displacement).
Rules:
- Use only facts stated in the report. Never guess or add outside knowledge.
- If the report does not say something, return an empty string for that field.
- Copy every number exactly as written in the report (same digits and separators).
- No opinions, no adjectives like "devastating", no markdown."""


class SummaryError(Exception):
    """Generation failed; the message is safe to store and show in logs."""


class QuotaReached(Exception):
    pass


@dataclass
class Generated:
    capsule: dict[str, str]
    model: str
    tokens_in: int = 0
    tokens_out: int = 0


class Provider(Protocol):
    model: str

    def summarize(self, title: str, text: str) -> Generated: ...


# ---- Providers -------------------------------------------------------------------


class FakeProvider:
    """Deterministic capsule from the source text. For development and tests."""

    model = "fake"

    def summarize(self, title: str, text: str) -> Generated:
        numbers = _NUMBER.findall(text)
        first_sentence = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
        return Generated(
            capsule={
                "what": " ".join(title.split()[:15]),
                "who": "",
                "response": " ".join(first_sentence.split()[:20]),
                "impact": f"{numbers[0].strip()} mentioned in the report" if numbers else "",
            },
            model=self.model,
            tokens_in=len(text.split()),
            tokens_out=40,
        )


class GeminiProvider:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str, timeout: float):
        if not api_key:
            raise SummaryError("LLM API key is not set")
        self._key, self.model, self._timeout = api_key, model, timeout

    def summarize(self, title: str, text: str) -> Generated:
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": f"Title: {title}\n\n{text}"}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {f: {"type": "STRING"} for f in FIELDS},
                    "required": list(FIELDS),
                },
            },
        }
        request = urllib.request.Request(
            self.URL.format(model=self.model),
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self._key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                data = json.load(response)
        except urllib.error.HTTPError as exc:
            raise SummaryError(f"LLM HTTP {exc.code}") from None  # never echo the request
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SummaryError(f"LLM unreachable: {type(exc).__name__}") from None
        try:
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            capsule = json.loads(raw)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
            raise SummaryError("LLM returned an unexpected response") from None
        usage = data.get("usageMetadata", {})
        return Generated(
            capsule=capsule,
            model=self.model,
            tokens_in=int(usage.get("promptTokenCount", 0)),
            tokens_out=int(usage.get("candidatesTokenCount", 0))
            + int(usage.get("thoughtsTokenCount", 0)),
        )


def make_provider(settings: Settings) -> Provider:
    if settings.llm_provider == "gemini":
        return GeminiProvider(
            settings.llm_api_key, settings.llm_model, settings.llm_timeout_seconds
        )
    return FakeProvider()


# ---- Source text and checks -------------------------------------------------------


def source_text(source_db: Path, report_id: str, max_words: int = SOURCE_WORDS) -> str:
    """The report's opening text as Sightline extracted it (web text first, then PDF)."""
    with connect_readonly(source_db) as conn:
        rows = conn.execute(
            """SELECT content FROM chunks WHERE report_id = ?
               ORDER BY (source_type = 'html') DESC, chunk_index""",
            [report_id],
        ).fetchall()
    words: list[str] = []
    for row in rows:
        words += _HEADER.sub("", row[0] or "").split()
        if len(words) >= max_words:
            break
    return " ".join(words[:max_words])


def _digits(value: str) -> str:
    return re.sub(r"[,.\s]", "", value)


def check_capsule(capsule: object, text: str) -> dict[str, str]:
    """Clean the model's capsule, or raise SummaryError if it cannot be trusted.

    text is everything the model saw (title and body): every figure must appear in it.
    """
    if not isinstance(capsule, dict):
        raise SummaryError("capsule is not an object")
    clean: dict[str, str] = {}
    for field in FIELDS:
        value = capsule.get(field) or ""
        if not isinstance(value, str):
            raise SummaryError(f"{field} is not text")
        value = " ".join(value.split())
        if len(value.split()) > MAX_FIELD_WORDS:
            raise SummaryError(f"{field} is too long")
        clean[field] = value
    if not any(clean.values()):
        raise SummaryError("capsule is empty")
    source_numbers = {_digits(n) for n in _NUMBER.findall(text)}
    for field, value in clean.items():
        for number in _NUMBER.findall(value):
            if _digits(number) not in source_numbers:
                raise SummaryError(f"figure not in source: {field}")
    return clean


# ---- Generate once -------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def get_summary(conn: sqlite3.Connection, card_id: int) -> dict:
    row = conn.execute(
        "SELECT status, text, model, version, error FROM summaries WHERE card_id = ?", [card_id]
    ).fetchone()
    if row is None:
        return {"status": "none", "capsule": None}
    capsule = json.loads(row["text"]) if row["status"] == "published" and row["text"] else None
    return {"status": row["status"], "capsule": capsule, "version": row["version"]}


def _check_caps(conn: sqlite3.Connection, settings: Settings) -> None:
    now = _now()
    month = now.strftime("%Y-%m")
    used_month = conn.execute(
        "SELECT COUNT(*) FROM budget_ledger WHERE kind = 'summary' AND month = ?", [month]
    ).fetchone()[0]
    used_hour = conn.execute(
        "SELECT COUNT(*) FROM budget_ledger WHERE kind = 'summary' AND created_at >= ?",
        [_iso(now - timedelta(hours=1))],
    ).fetchone()[0]
    if used_month >= settings.llm_monthly_limit or used_hour >= settings.llm_hourly_limit:
        raise QuotaReached


def _claim(conn: sqlite3.Connection, card_id: int) -> bool:
    """Take the generation lock for this card. False if someone else holds it or it is done."""
    now = _now()
    inserted = conn.execute(
        """INSERT INTO summaries (card_id, status, attempts, started_at)
           VALUES (?, 'generating', 1, ?) ON CONFLICT (card_id) DO NOTHING""",
        [card_id, _iso(now)],
    ).rowcount
    if inserted:
        return True
    # Retry a failure, or take over an abandoned run. The WHERE makes it atomic.
    return bool(
        conn.execute(
            """UPDATE summaries
               SET status = 'generating', attempts = attempts + 1, started_at = ?,
                   error = NULL, updated_at = ?
               WHERE card_id = ? AND attempts < ? AND (
                   status = 'failed'
                   OR (status = 'generating' AND started_at < ?))""",
            [_iso(now), _iso(now), card_id, MAX_ATTEMPTS, _iso(now - STALE_AFTER)],
        ).rowcount
    )


def request_summary(
    conn: sqlite3.Connection, card_id: int, settings: Settings, provider: Provider
) -> dict:
    """Return the stored summary, or generate it once. Caller checks the card may be summarized."""
    current = get_summary(conn, card_id)
    if current["status"] in ("published", "in_review"):
        return current
    _check_caps(conn, settings)
    if not _claim(conn, card_id):
        return get_summary(conn, card_id)  # generating elsewhere, or out of attempts

    card = conn.execute("SELECT title, source_id FROM cards WHERE id = ?", [card_id]).fetchone()
    try:
        text = source_text(settings.source_db_path, card["source_id"])
        if len(text.split()) < 40:
            raise SummaryError("not enough source text")
        generated = provider.summarize(card["title"], text)
        _record_cost(conn, card_id, generated, settings)  # counts even if the checks fail
        capsule = check_capsule(generated.capsule, f"{card['title']}\n{text}")
    except SummaryError as exc:
        _fail(conn, card_id, str(exc))
        return get_summary(conn, card_id)
    except Exception:  # noqa: BLE001 — never leave the lock held
        _fail(conn, card_id, "internal error")
        raise
    _publish(conn, card_id, capsule, generated.model)
    return get_summary(conn, card_id)


def _fail(conn: sqlite3.Connection, card_id: int, error: str) -> None:
    conn.execute(
        "UPDATE summaries SET status = 'failed', error = ?, updated_at = ? WHERE card_id = ?",
        [error[:200], _iso(_now()), card_id],
    )


def _record_cost(
    conn: sqlite3.Connection, card_id: int, generated: Generated, settings: Settings
) -> None:
    cost = (
        generated.tokens_in * settings.llm_price_in_per_m
        + generated.tokens_out * settings.llm_price_out_per_m
    ) / 1_000_000
    conn.execute(
        """INSERT INTO budget_ledger (month, kind, card_id, model, tokens_in, tokens_out, cost_usd)
           VALUES (?, 'summary', ?, ?, ?, ?, ?)""",
        [
            _now().strftime("%Y-%m"),
            card_id,
            generated.model,
            generated.tokens_in,
            generated.tokens_out,
            cost,
        ],
    )


def _publish(conn: sqlite3.Connection, card_id: int, capsule: dict[str, str], model: str) -> None:
    now = _iso(_now())
    text = json.dumps(capsule, ensure_ascii=False)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            """UPDATE summaries SET status = 'published', text = ?, model = ?, error = NULL,
                   published_at = ?, updated_at = ? WHERE card_id = ?""",
            [text, model, now, now, card_id],
        )
        summary_id, version = conn.execute(
            "SELECT id, version FROM summaries WHERE card_id = ?", [card_id]
        ).fetchone()
        conn.execute(
            """INSERT INTO summary_versions (summary_id, version, text, model, reason)
               VALUES (?, ?, ?, ?, 'generated')""",
            [summary_id, version, text, model],
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def drop_fake(conn: sqlite3.Connection) -> int:
    """Remove summaries made by the fake provider (development only)."""
    return conn.execute("DELETE FROM summaries WHERE model = 'fake'").rowcount
