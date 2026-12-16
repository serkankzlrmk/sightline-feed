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


def test_figures_must_come_from_the_source():
    ok = {"what": "Floods in 14 districts", "impact": "12,500 displaced; CHF 1.2 million appeal"}
    assert check_capsule(ok, LONG)["impact"] == "12,500 displaced; CHF 1.2 million appeal"
    with pytest.raises(SummaryError, match="figure not in source"):
        check_capsule({"impact": "15,000 displaced"}, LONG)


@pytest.mark.parametrize(
    "capsule",
    [None, "text", {}, {"what": ""}, {"what": 5}, {"what": "word " * 40}],
)
def test_untrustworthy_capsules_are_rejected(capsule):
    with pytest.raises(SummaryError):
        check_capsule(capsule, LONG)


def test_capsule_is_trimmed_to_known_fields():
    out = check_capsule({"what": "  Floods \n hit ", "extra": "x"}, LONG)
    assert out == {"what": "Floods hit", "who": "", "response": "", "impact": ""}


# ---- generate once -----------------------------------------------------------------


def test_generated_once_then_served_from_store(client):
    cid = card_id(client, 1)
    first = client.post(f"/feed/v1/items/{cid}/summary").json()
    assert first["status"] == "published"
    assert set(first["capsule"]) == {"what", "who", "response", "impact"}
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
    bad = Scripted({"what": "Floods", "impact": "99,999 people"})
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
    spy = Scripted({"what": "Floods"})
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
            "candidates": [{"content": {"parts": [{"text": json.dumps({"what": "Floods"})}]}}],
            "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 60},
        }
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    provider = summaries.GeminiProvider("test-key", "gemini-test", 5)
    out = provider.summarize("Title", LONG)
    assert out.capsule == {"what": "Floods"} and (out.tokens_in, out.tokens_out) == (900, 60)
    assert "test-key" not in seen["url"]  # key goes in a header, never the URL
    assert seen["headers"]["X-goog-api-key"] == "test-key"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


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
