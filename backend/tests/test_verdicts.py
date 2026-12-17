from datetime import timedelta

import pytest

from app import verdicts
from tests.test_summaries import card_id, client  # noqa: F401  (fixture)

READER = "11111111-1111-4111-8111-111111111111"


def device(n: int) -> dict:
    return {"x-device-id": f"{n:08d}-1111-4111-8111-111111111111"}


@pytest.fixture
def summarized(client):  # noqa: F811
    cid = card_id(client, 1)
    assert client.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "published"
    return client, cid


def later(monkeypatch, seconds: int):
    real = verdicts._now()
    monkeypatch.setattr(verdicts, "_now", lambda: real + timedelta(seconds=seconds))


def vote(api, cid, n, verdict="correct", note=None):
    body = {"verdict": verdict} | ({"note": note} if note else {})
    return api.put(f"/feed/v1/items/{cid}/verdict", json=body, headers=device(n))


def test_feedback_needs_the_report_opened_first(summarized):
    api, cid = summarized
    assert vote(api, cid, 1).status_code == 409
    assert vote(api, cid, 1).json()["detail"] == "open_source_first"


def test_a_quick_tap_after_opening_does_not_count(summarized):
    api, cid = summarized
    assert api.post(f"/feed/v1/items/{cid}/opened", headers=device(1)).status_code == 204
    assert vote(api, cid, 1).json()["detail"] == "too_soon"


def test_a_reader_who_opened_the_report_can_give_feedback(summarized, monkeypatch):
    api, cid = summarized
    api.post(f"/feed/v1/items/{cid}/opened", headers=device(1))
    later(monkeypatch, 25)
    res = vote(api, cid, 1, "wrong", note="  The   figure is for 2025 ")
    assert res.status_code == 200 and res.json() == {"verdict": "wrong", "pulled": False}
    # changing your mind replaces the vote, it does not add one
    assert vote(api, cid, 1, "correct").json()["pulled"] is False


def test_reopening_does_not_reset_the_clock(summarized, monkeypatch):
    api, cid = summarized
    api.post(f"/feed/v1/items/{cid}/opened", headers=device(1))
    later(monkeypatch, 25)
    api.post(f"/feed/v1/items/{cid}/opened", headers=device(1))
    assert vote(api, cid, 1).status_code == 200


def test_enough_wrong_votes_pull_the_key_facts(summarized, monkeypatch):
    api, cid = summarized
    for n in range(1, 4):
        api.post(f"/feed/v1/items/{cid}/opened", headers=device(n))
    later(monkeypatch, 25)
    assert vote(api, cid, 1, "wrong").json()["pulled"] is False
    assert vote(api, cid, 2, "wrong").json()["pulled"] is False
    assert vote(api, cid, 3, "wrong").json()["pulled"] is True
    card = api.get(f"/feed/v1/items/{cid}").json()
    assert card["summary"] is None  # back to the report text
    # and it is not generated again behind the reviewers' backs
    assert api.post(f"/feed/v1/items/{cid}/summary").json()["status"] == "in_review"
    assert vote(api, cid, 1).status_code == 404


def test_correct_votes_hold_off_a_pull(summarized, monkeypatch):
    api, cid = summarized
    for n in range(1, 8):
        api.post(f"/feed/v1/items/{cid}/opened", headers=device(n))
    later(monkeypatch, 25)
    for n in range(1, 5):
        vote(api, cid, n, "correct")
    for n in range(5, 8):
        assert vote(api, cid, n, "wrong").json()["pulled"] is False


@pytest.mark.parametrize(
    ("body", "headers"),
    [
        ({"verdict": "maybe"}, device(1)),
        ({"verdict": "wrong", "note": "x" * 1001}, device(1)),
        ({"verdict": "wrong"}, {"x-device-id": "not-a-uuid"}),
        ({"verdict": "wrong"}, {}),
    ],
)
def test_bad_feedback_is_refused(summarized, body, headers):
    api, cid = summarized
    res = api.put(f"/feed/v1/items/{cid}/verdict", json=body, headers=headers)
    assert res.status_code in (400, 422)


def test_unknown_card(client):  # noqa: F811
    assert client.post("/feed/v1/items/999999/opened", headers=device(1)).status_code == 404
