import io
import json
import sqlite3
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app import main, summaries
from app.db import connect
from app.summaries import Generated, SummaryError, check_capsule
from app.sync import sync
from tests.conftest import report, write_source_db

LONG = (
    "Heavy rain on 22 November 2026 flooded 14 districts. About 12,500 people were displaced "
    "and 3 health centres were damaged. The Red Cross and local authorities opened 40 shelters "
    "and are distributing food and clean water. An appeal for CHF 1.2 million was launched to "
    "support 25,000 people over the next six months while roads are being repaired by teams."
)
REPORTS = [
    report(1, chunks=[("html", 0, f"[REPORT: x]\n{LONG}")]),
    report(2, source="ACLED", chunks=[("html", 0, LONG)]),  # link-only licence
    report(3, chunks=[("html", 0, "Too short.")]),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    src, db = tmp_path / "src.db", tmp_path / "feed.db"
    write_source_db(src, REPORTS)
    monkeypatch.setattr(main.settings, "source_db_path", src)
    monkeypatch.setattr(main.settings, "db_path", db)
    monkeypatch.setattr(main.settings, "llm_provider", "fake")
    monkeypatch.setattr(main.settings, "llm_monthly_limit", 100)
    monkeypatch.setattr(main.settings, "llm_hourly_limit", 100)
    with TestClient(main.app) as c:
        conn = connect(db)
        sync(conn, src)
        conn.close()
        yield c


def card_id(client, source_id):
    db = sqlite3.connect(main.settings.db_path)
    return db.execute("SELECT id FROM cards WHERE source_id = ?", [str(source_id)]).fetchone()[0]


def ledger_rows():
    return (
        sqlite3.connect(main.settings.db_path)
        .execute("SELECT COUNT(*) FROM budget_ledger")
        .fetchone()[0]
    )


class Scripted:
    """Provider that returns a fixed capsule and counts calls."""

    model = "scripted"

    def __init__(self, capsule):
        self.capsule, self.calls = capsule, 0

    def summarize(self, title, text):
        self.calls += 1
        return Generated(capsule=self.capsule, model=self.model, tokens_in=10, tokens_out=5)


# ---- checks ------------------------------------------------------------------------


def line(label, text):
    return {"label": label, "text": text}


def test_figures_must_come_from_the_source():
    ok = {"lines": [line("Key figures", "12,500 displaced; CHF 1.2 million appeal")]}
    assert check_capsule(ok, LONG) == ok
    with pytest.raises(SummaryError, match="figure not in source"):
        check_capsule({"lines": [line("Key figures", "15,000 displaced")]}, LONG)


@pytest.mark.parametrize(
    ("figure", "source", "found"),
    [
        ("920 736", "inscrits 920 736 254 300 ménages", True),  # French spaces, table row
        ("920,736", "inscrits 920\u202f736 personnes", True),  # narrow no-break space
        ("1,2", "CHF 1.2 million", True),  # decimal comma vs dot
        ("379,748", "December 2026 379,748 people", True),  # next to another number
        ("1,200", "USD 1,200,000", False),  # a prefix of a bigger number
        ("200,000", "USD 1,200,000", False),  # a suffix of a bigger number
        ("379,748", "assisted 233,690 and 146,058 people", False),  # a sum made up
        ("12", "in 2026", False),
        ("2026", "in 2026.", True),
        ("69%", "69% des réfugiés", True),
    ],
)
def test_figure_matching(figure, source, found):
    for f in summaries._figures(figure):
        assert summaries._in_source(f, source) is found


@pytest.mark.parametrize(
    "capsule",
    [
        None,
        "text",
        {},
        {"lines": "x"},
        {"lines": []},
        {"lines": [line("What happened", "")]},
        {"lines": [line("Opinion", "Floods")]},  # label not allowed
        {"lines": [line("What happened", 5)]},
        {"lines": [line("What happened", "word " * 30)]},
        {"lines": [line("Needs", "Food"), line("Needs", "Water")]},  # label twice
    ],
)
def test_untrustworthy_capsules_are_rejected(capsule):
    with pytest.raises(SummaryError):
        check_capsule(capsule, LONG)


def test_short_reports_get_short_capsules():
    four = {
        "lines": [
            line("What happened", "Floods in 14 districts"),
            line("Who is affected", "12,500 people"),
            line("Response", "40 shelters"),
            line("Funding", "CHF 1.2 million"),
        ]
    }
    assert len(check_capsule(four, LONG * 6)["lines"]) == 4
    assert len(check_capsule(four, LONG)["lines"]) == summaries.SHORT_MAX_LINES


def test_lines_are_tidied():
    out = check_capsule(
        {"lines": [line("Response", "  40 \n shelters "), line("Needs", " ")]}, LONG
    )
    assert out == {"lines": [line("Response", "40 shelters")]}


# ---- generate once -----------------------------------------------------------------


def test_generated_once_then_served_from_store(client):
    cid = card_id(client, 1)
    first = client.post(f"/feed/v1/items/{cid}/summary").json()
    assert first["status"] == "published"
    assert first["capsule"]["lines"][0]["label"] in summaries.LABELS
    second = client.post(f"/feed/v1/items/{cid}/summary").json()
    assert second == first
    assert ledger_rows() == 1
    card = client.get(f"/feed/v1/items/{cid}").json()
    assert card["summary"] == first["capsule"]
    listed = {c["id"]: c for c in client.get("/feed/v1").json()["cards"]}
    assert listed[cid]["summary"] == first["capsule"]
    assert client.get(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"


def test_link_only_and_unknown_cards(client):
    assert client.post(f"/feed/v1/items/{card_id(client, 2)}/summary").status_code == 403
    assert client.post("/feed/v1/items/9999/summary").status_code == 404


def test_short_source_fails_honestly(client):
    body = client.post(f"/feed/v1/items/{card_id(client, 3)}/summary").json()
    assert body == {"status": "failed", "capsule": None, "version": 1}
    assert ledger_rows() == 0  # the model was never called


def test_failed_checks_retry_a_bounded_number_of_times(client, monkeypatch):
    bad = Scripted({"lines": [line("Key figures", "99,999 people")]})
    monkeypatch.setattr(summaries, "make_provider", lambda s: bad)
    cid = card_id(client, 1)
    for _ in range(5):
        assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "failed"
    assert bad.calls == summaries.MAX_ATTEMPTS
    assert ledger_rows() == summaries.MAX_ATTEMPTS  # every paid call is counted


def test_concurrent_request_waits_instead_of_generating_again(client, monkeypatch):
    cid = card_id(client, 1)
    db = sqlite3.connect(main.settings.db_path)
    db.execute(
        "INSERT INTO summaries (card_id, status, attempts, started_at) "
        "VALUES (?, 'generating', 1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
        [cid],
    )
    db.commit()
    spy = Scripted({"lines": [line("What happened", "Floods")]})
    monkeypatch.setattr(summaries, "make_provider", lambda s: spy)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "generating"
    assert spy.calls == 0
    # An abandoned run is taken over.
    db.execute("UPDATE summaries SET started_at = '2020-01-01T00:00:00Z' WHERE card_id = ?", [cid])
    db.commit()
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    assert spy.calls == 1


def test_caps_stop_new_generation_but_not_stored_summaries(client, monkeypatch):
    cid = card_id(client, 1)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    monkeypatch.setattr(main.settings, "llm_monthly_limit", 1)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    db = sqlite3.connect(main.settings.db_path)
    db.execute("DELETE FROM summaries")
    db.commit()
    res = client.post(f"/feed/v1/items/{cid}/summary")
    assert res.status_code == 503 and res.json()["status"] == "quota"


def test_missing_key_is_unavailable_not_an_error(client, monkeypatch):
    monkeypatch.setattr(main.settings, "llm_provider", "gemini")
    monkeypatch.setattr(main.settings, "llm_api_key", "")
    res = client.post(f"/feed/v1/items/{card_id(client, 1)}/summary")
    assert res.status_code == 503 and res.json()["status"] == "unavailable"


# ---- Gemini adapter (no network) -----------------------------------------------------


def test_gemini_request_and_response(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"], seen["headers"] = request.full_url, dict(request.header_items())
        seen["body"] = json.loads(request.data)
        payload = {
            "candidates": [{"content": {"parts": [{"text": json.dumps({"lines": []})}]}}],
            "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 60},
        }
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    provider = summaries.GeminiProvider("test-key", "gemini-test", 5)
    out = provider.summarize("Title", LONG)
    assert out.capsule == {"lines": []} and (out.tokens_in, out.tokens_out) == (900, 60)
    assert "test-key" not in seen["url"]  # key goes in a header, never the URL
    assert seen["headers"]["X-goog-api-key"] == "test-key"
    config = seen["body"]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    label = config["responseSchema"]["properties"]["lines"]["items"]["properties"]["label"]
    assert label["enum"] == list(summaries.LABELS)
    # thinking is billed as output: it must stay capped
    assert config["maxOutputTokens"] == 400
    assert config["thinkingConfig"] == {"thinkingLevel": "low"}


def test_gemini_errors_do_not_leak_details(monkeypatch):
    def boom(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "quota", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(SummaryError) as exc:
        summaries.GeminiProvider("test-key", "m", 5).summarize("T", LONG)
    assert str(exc.value) == "LLM HTTP 429"


def test_fake_summaries_are_dropped_when_a_real_provider_starts(client, monkeypatch):
    cid = card_id(client, 1)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    monkeypatch.setattr(main.settings, "llm_provider", "gemini")
    with TestClient(main.app):  # startup runs again
        pass
    assert client.get(f"/feed/v1/items/{cid}").json()["summary"] is None


def test_a_failed_publish_releases_the_lock(client, monkeypatch):
    def boom(*args):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(summaries, "_publish", boom)
    cid = card_id(client, 1)
    with pytest.raises(sqlite3.OperationalError):
        client.post(f"/feed/v1/items/{cid}/summary")
    db = sqlite3.connect(main.settings.db_path)
    row = db.execute("SELECT status, error FROM summaries WHERE card_id = ?", [cid]).fetchone()
    assert row == ("failed", "internal error")


def test_dropping_fake_summaries_lets_new_ones_publish(client):
    cid = card_id(client, 1)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    db = connect(main.settings.db_path)
    assert summaries.drop_fake(db) == 1
    assert db.execute("SELECT count(*) FROM summary_versions").fetchone()[0] == 0
    # the deleted summary id may be handed out again; it must still publish
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
