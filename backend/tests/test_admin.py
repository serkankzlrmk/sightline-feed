import pytest

from app import limits, main
from tests.test_summaries import client  # noqa: F401  (fixture)
from tests.test_verdicts import device, later, summarized, vote  # noqa: F401  (fixtures)

TOKEN = "t" * 40
AUTH = {"authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def admin_on(monkeypatch):
    monkeypatch.setattr(main.settings, "admin_token", TOKEN)


@pytest.fixture
def flagged(summarized, monkeypatch, admin_on):  # noqa: F811
    api, cid = summarized
    for n in range(1, 4):
        api.post(f"/feed/v1/items/{cid}/opened", headers=device(n))
    later(monkeypatch, 25)
    for n in range(1, 4):
        vote(api, cid, n, "wrong", note=f"wrong figure {n}")
    return api, cid


def test_panel_is_off_without_a_long_token(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(main.settings, "admin_token", "short")
    assert client.get("/admin/v1/me", headers={"authorization": "Bearer short"}).status_code == 404


def test_wrong_token_is_refused_and_limited(client, admin_on):  # noqa: F811
    for _ in range(10):
        assert client.get("/admin/v1/me", headers={"authorization": "Bearer x"}).status_code == 401
    assert client.get("/admin/v1/me", headers={"authorization": "Bearer x"}).status_code == 429
    # once limited, even the right token waits: guessing gains nothing
    assert client.get("/admin/v1/me", headers=AUTH).status_code == 429
    limits.reset()
    assert client.get("/admin/v1/me", headers=AUTH).json() == {"ok": True}


def test_flagged_list_shows_notes(flagged):
    api, cid = flagged
    items = api.get("/admin/v1/flagged", headers=AUTH).json()["items"]
    assert [i["card_id"] for i in items] == [cid]
    assert items[0]["wrong"] == 3 and len(items[0]["notes"]) == 3
    assert items[0]["capsule"]["lines"]


def test_restore_publishes_a_new_version_with_fresh_votes(flagged):
    api, cid = flagged
    assert api.post(f"/admin/v1/flagged/{cid}/restore", headers=AUTH).status_code == 204
    assert api.get(f"/feed/v1/items/{cid}").json()["summary"] is not None
    assert api.get("/admin/v1/flagged", headers=AUTH).json()["items"] == []
    # earlier votes were for the old version: the same reader may vote again
    assert vote(api, cid, 1, "correct").status_code == 200


def test_regenerate_makes_fresh_key_facts(flagged):
    api, cid = flagged
    assert api.post(f"/admin/v1/flagged/{cid}/regenerate", headers=AUTH).status_code == 204
    assert api.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"


def test_remove_hides_them_for_good(flagged):
    api, cid = flagged
    assert api.post(f"/admin/v1/flagged/{cid}/remove", headers=AUTH).status_code == 204
    assert api.get(f"/feed/v1/items/{cid}").json()["summary"] is None
    assert api.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "failed"
    assert api.post(f"/admin/v1/flagged/{cid}/restore", headers=AUTH).status_code == 404


def test_notifications_are_stored_until_push_is_set_up(client, admin_on):  # noqa: F811
    sent = client.post(
        "/admin/v1/notifications",
        headers=AUTH,
        json={"title": "New reports", "body": "42 new reports today", "audience": "all"},
    )
    assert sent.status_code == 201 and sent.json()["status"] == "not_configured"
    country = client.post(
        "/admin/v1/notifications",
        headers=AUTH,
        json={"title": "Sudan", "body": "New report", "audience": "country", "country": "SDN"},
    ).json()
    assert country["country"] == "SDN"
    listed = client.get("/admin/v1/notifications", headers=AUTH).json()["items"]
    assert [n["title"] for n in listed] == ["Sudan", "New reports"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": " ", "body": "x"},
        {"title": "x", "body": "y", "audience": "country"},
        {"title": "x", "body": "y", "audience": "all", "country": "SDN"},
        {"title": "x" * 81, "body": "y"},
        {"title": "x", "body": "y", "audience": "country", "country": "sudan"},
    ],
)
def test_bad_notifications_are_rejected(client, admin_on, payload):  # noqa: F811
    assert client.post("/admin/v1/notifications", headers=AUTH, json=payload).status_code == 422


def test_switches(client, admin_on):  # noqa: F811
    assert client.get("/admin/v1/switches", headers=AUTH).json() == {
        "auto_digest": False,
        "auto_country_alerts": False,
    }
    out = client.put("/admin/v1/switches", headers=AUTH, json={"auto_digest": True, "x": True})
    assert out.json() == {"auto_digest": True, "auto_country_alerts": False}


def test_admin_needs_a_token_at_all(client, admin_on):  # noqa: F811
    assert client.get("/admin/v1/flagged").status_code == 401
