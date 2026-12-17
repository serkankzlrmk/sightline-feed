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

# The model picks the 1-4 labels that fit the report; the UI shows them as given.
LABELS = (
    "What happened",
    "Who is affected",
    "Response",
    "Key figures",
    "Needs",
    "Funding",
    "Key finding",
    "What it shows",
)
MAX_LINES = 4
SHORT_SOURCE_WORDS = 250  # below this, at most SHORT_MAX_LINES lines
SHORT_MAX_LINES = 2
MAX_LINE_WORDS = 25
SOURCE_WORDS = 1500
MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=2)  # a 'generating' row older than this was abandoned

_HEADER = re.compile(r"^\[[^\]]*\]\s*")

SYSTEM_PROMPT = (
    """You turn one humanitarian report into a few key facts for a news feed.
Return JSON: {"lines": [{"label": ..., "text": ...}]}.

Pick the lines that matter most for THIS kind of report, most important first:
- News or press release: usually "What happened" and "Who is affected".
- Situation report or update: "Key figures", "Response", maybe "Needs".
- Appeal or funding document: "Funding" and "Who is affected".
- Assessment or analysis: "Key finding" and "Needs".
- Map or infographic: "What it shows" and "Key figures".
Labels must be exactly one of: """
    + ", ".join(f'"{x}"' for x in LABELS)
    + """.

Length: as short as the report allows. A short report gets 1 or 2 lines; never more
than 4. Each line is one plain sentence fragment, ideally under 12 words, never over 20.
Rules:
- Use only facts stated in the report. Never guess, never add outside knowledge.
- Leave out anything the report does not say. Do not use a label twice.
- Copy every number exactly as written in the report. Do not add numbers up.
- Write in English even if the report is not. No opinions, no adjectives like
  "devastating", no markdown."""
)


class SummaryError(Exception):
    """Generation failed; the message is safe to store and show in logs."""


class QuotaReached(Exception):
    pass


@dataclass
class Generated:
    capsule: dict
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
        first_sentence = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
        lines = [{"label": "What happened", "text": " ".join(title.split()[:12])}]
        if len(text.split()) >= SHORT_SOURCE_WORDS:
            lines.append({"label": "Response", "text": " ".join(first_sentence.split()[:12])})
        return Generated(
            capsule={"lines": lines},
            model=self.model,
            tokens_in=len(text.split()),
            tokens_out=40,
        )


class GeminiProvider:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float,
        max_output_tokens: int = 400,
        thinking: str = "low",
    ):
        if not api_key:
            raise SummaryError("LLM API key is not set")
        self._key, self.model, self._timeout = api_key, model, timeout
        self._max_out, self._thinking = max_output_tokens, thinking

    def summarize(self, title: str, text: str) -> Generated:
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": f"Title: {title}\n\n{text}"}]}],
            "generationConfig": {
                "temperature": 0.1,
                # A capsule is ~100 tokens. Thinking tokens are billed as output, and this
                # is extraction, not reasoning, so keep thinking minimal and cap the total.
                "maxOutputTokens": self._max_out,
                "thinkingConfig": {"thinkingLevel": self._thinking},
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "lines": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "label": {"type": "STRING", "enum": list(LABELS)},
                                    "text": {"type": "STRING"},
                                },
                                "required": ["label", "text"],
                            },
                        }
                    },
                    "required": ["lines"],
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
            settings.llm_api_key,
            settings.llm_model,
            settings.llm_timeout_seconds,
            settings.llm_max_output_tokens,
            settings.llm_thinking,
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


_SEP = "[,.\u00a0\u202f ]"  # thousands/decimal separators: comma, dot, (narrow) no-break space


def _figures(value: str) -> list[str]:
    """Numbers in a capsule line, as digit groups: '1,200,000' and '996 364' each count once."""
    return re.findall(r"\d+(?:" + _SEP + r"\d+)*", value)


def _in_source(figure: str, source: str) -> bool:
    """True if the figure is written in the source, whatever separators each side uses.

    The match may not continue into a longer number ('1,200' is not in '1,200,000'),
    but a space-separated neighbour in a table is fine ('920 736' in '920 736 254 300').
    """
    digits = re.sub(r"\D", "", figure)
    body = "".join(d + _SEP + "?" for d in digits[:-1]) + digits[-1]
    return re.search(r"(?<![\d,.])" + body + r"(?![\d]|[,.]\d)", source) is not None


def check_capsule(capsule: object, text: str) -> dict:
    """Clean the model's capsule, or raise SummaryError if it cannot be trusted.

    text is everything the model saw (title and body): every figure must appear in it.
    Short sources get short capsules: the line limit is enforced, not just requested.
    """
    lines = capsule.get("lines") if isinstance(capsule, dict) else None
    if not isinstance(lines, list):
        raise SummaryError("capsule has no lines")
    clean: list[dict[str, str]] = []
    for line in lines:
        if not isinstance(line, dict):
            raise SummaryError("line is not an object")
        label, value = line.get("label"), line.get("text")
        if label not in LABELS:
            raise SummaryError("unknown label")
        if not isinstance(value, str):
            raise SummaryError("line is not text")
        value = " ".join(value.split())
        if not value:
            continue
        if len(value.split()) > MAX_LINE_WORDS:
            raise SummaryError("line is too long")
        if any(c["label"] == label for c in clean):
            raise SummaryError("label used twice")
        for figure in _figures(value):
            if not _in_source(figure, text):
                raise SummaryError(f"figure not in source: {label}")
        clean.append({"label": label, "text": value})
    if not clean:
        raise SummaryError("capsule is empty")
    limit = SHORT_MAX_LINES if len(text.split()) < SHORT_SOURCE_WORDS else MAX_LINES
    return {"lines": clean[:limit]}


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
        if len(text.split()) < 25:
            raise SummaryError("not enough source text")
        generated = provider.summarize(card["title"], text)
        _record_cost(conn, card_id, generated, settings)  # counts even if the checks fail
        capsule = check_capsule(generated.capsule, f"{card['title']}\n{text}")
        _publish(conn, card_id, capsule, generated.model)
    except SummaryError as exc:
        _fail(conn, card_id, str(exc))
    except Exception:  # noqa: BLE001 — never leave the lock held
        _fail(conn, card_id, "internal error")
        raise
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


def _publish(conn: sqlite3.Connection, card_id: int, capsule: dict, model: str) -> None:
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
    """Remove summaries made by the fake provider (development only), with their history.

    The history goes first: SQLite may reuse a deleted summary id, and a leftover
    version row would then block the next publish under that id.
    """
    conn.execute("BEGIN IMMEDIATE")
    conn.execute(
        """DELETE FROM summary_versions WHERE model = 'fake'
              OR summary_id IN (SELECT id FROM summaries WHERE model = 'fake')"""
    )
    count = conn.execute("DELETE FROM summaries WHERE model = 'fake'").rowcount
    conn.execute("COMMIT")
    return count
