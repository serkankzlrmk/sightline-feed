from app import source_health
from tests.test_admin import AUTH, admin_on  # noqa: F401
from tests.test_summaries import client  # noqa: F401
from tests.test_verdicts import device


def test_broken_report_triggers_lazy_404_check_and_respects_cooldown(client, monkeypatch):  # noqa: F811
    calls = []

    def fake_check(url: str) -> bool | None:
        calls.append(url)
        return True

    monkeypatch.setattr(source_health, "check_url_removed", fake_check)
    cid = client.get("/feed/v1").json()["cards"][0]["id"]

    r1 = client.post(f"/feed/v1/items/{cid}/broken", headers=device(1))
    assert r1.status_code == 200
    assert r1.json() == {"reported": True, "source_status": "removed", "report_count": 1}
    assert len(calls) == 1

    # Second report from another device increments count without re-checking a removed source.
    r2 = client.post(f"/feed/v1/items/{cid}/broken", headers=device(2))
    assert r2.status_code == 200
    assert r2.json() == {"reported": True, "source_status": "removed", "report_count": 2}
    assert len(calls) == 1

    # Public card now exposes source_status == 'removed'.
    card = client.get(f"/feed/v1/items/{cid}").json()
    assert card["source_status"] == "removed"


def test_transient_check_error_does_not_mark_source_removed(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(source_health, "check_url_removed", lambda url: None)
    cid = client.get("/feed/v1").json()["cards"][0]["id"]

    res = client.post(f"/feed/v1/items/{cid}/broken", headers=device(1))
    assert res.status_code == 200
    assert res.json()["source_status"] == "ok"


def test_admin_broken_hide_mark_removed_and_restore(client, admin_on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(source_health, "check_url_removed", lambda url: True)
    cards = client.get("/feed/v1").json()["cards"]
    cid = cards[0]["id"]

    client.post(f"/feed/v1/items/{cid}/broken", headers=device(1))

    broken = client.get("/admin/v1/broken", headers=AUTH).json()["items"]
    assert len(broken) == 1
    assert broken[0]["card_id"] == cid
    assert broken[0]["source_status"] == "removed"
    assert broken[0]["broken_reports"] == 1
    assert broken[0]["hidden"] is False

    # Hide card -> disappears from public feed.
    assert client.post(f"/admin/v1/broken/{cid}/hide", headers=AUTH).status_code == 204
    feed_ids = [c["id"] for c in client.get("/feed/v1").json()["cards"]]
    assert cid not in feed_ids

    # Mark removed -> visible again in feed with source_status='removed'.
    assert client.post(f"/admin/v1/broken/{cid}/mark_removed", headers=AUTH).status_code == 204
    feed_cards = client.get("/feed/v1").json()["cards"]
    match = next(c for c in feed_cards if c["id"] == cid)
    assert match["source_status"] == "removed"

    # Restore -> visible, source_status='ok', broken_reports cleared, gone from admin broken list.
    assert client.post(f"/admin/v1/broken/{cid}/restore", headers=AUTH).status_code == 204
    feed_cards = client.get("/feed/v1").json()["cards"]
    match = next(c for c in feed_cards if c["id"] == cid)
    assert match["source_status"] == "ok"
    assert client.get("/admin/v1/broken", headers=AUTH).json()["items"] == []
