import pytest

from app import limits
from tests.test_summaries import card_id, client  # noqa: F401  (fixture)


def device(n: int) -> dict:
    return {"x-device-id": f"{n:08d}-1111-4111-8111-111111111111"}


@pytest.fixture
def tight(monkeypatch):
    monkeypatch.setitem(limits.RULES, "like", (3, 60))
    monkeypatch.setitem(limits.RULES, "summary", (2, 3600))
    monkeypatch.setattr(limits, "IP_FACTOR", 2)


def test_a_device_is_slowed_down(client, tight):  # noqa: F811
    cid = card_id(client, 1)
    codes = [
        client.put(f"/feed/v1/items/{cid}/like", headers=device(1)).status_code for _ in range(4)
    ]
    assert codes == [200, 200, 200, 429]
    res = client.put(f"/feed/v1/items/{cid}/like", headers=device(1))
    assert int(res.headers["retry-after"]) > 0


def test_new_device_ids_do_not_escape_the_ip_limit(client, tight):  # noqa: F811
    cid = card_id(client, 1)
    codes = [
        client.put(f"/feed/v1/items/{cid}/like", headers=device(n)).status_code for n in range(7)
    ]
    assert codes.count(429) == 1  # 3 per device, 6 per IP


def test_only_new_generations_count_for_summaries(client, tight):  # noqa: F811
    stored, short = card_id(client, 1), card_id(client, 3)
    # the first call generates; asking for the stored capsule again costs nothing
    for _ in range(5):
        assert client.post(f"/feed/v1/items/{stored}/summary", headers=device(1)).status_code == 200
    # a failed one may be retried, and each retry is a new generation
    assert client.post(f"/feed/v1/items/{short}/summary", headers=device(1)).status_code == 200
    assert client.post(f"/feed/v1/items/{short}/summary", headers=device(1)).status_code == 429


def test_a_forwarded_address_is_trusted_only_from_our_own_server():
    class Req:
        def __init__(self, host, header):
            self.client = type("C", (), {"host": host})()
            self.headers = {"x-feed-client-ip": header} if header else {}

    assert limits.client_ip(Req("127.0.0.1", "203.0.113.7")) == "203.0.113.7"
    assert limits.client_ip(Req("::1", "203.0.113.7")) == "203.0.113.7"
    assert limits.client_ip(Req("198.51.100.2", "203.0.113.7")) == "198.51.100.2"
    assert limits.client_ip(Req("198.51.100.2", None)) == "198.51.100.2"
    # the web server in another container is trusted once its network is listed
    assert limits.client_ip(Req("172.19.0.7", "203.0.113.7")) == "172.19.0.7"


def test_a_docker_network_can_be_trusted(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "trusted_proxies", ["172.16.0.0/12"])

    class Req:
        client = type("C", (), {"host": "172.19.0.7"})()
        headers = {"x-feed-client-ip": "203.0.113.7"}

    assert limits.client_ip(Req()) == "203.0.113.7"


def test_general_feedback_is_stored_without_who_sent_it(client):  # noqa: F811
    import sqlite3

    from app import main

    res = client.post(
        "/feed/v1/feedback",
        json={"kind": "language", "message": "  Arabic please "},
        headers=device(1),
    )
    assert res.status_code == 204
    rows = sqlite3.connect(main.settings.db_path).execute("SELECT * FROM feedback").fetchall()
    assert len(rows) == 1 and rows[0][1:3] == ("language", "Arabic please")
    assert all("1111" not in str(v) for v in rows[0])  # no device id anywhere


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "spam", "message": "x"},
        {"kind": "bug", "message": ""},
        {"kind": "bug", "message": "   "},
        {"kind": "bug", "message": "x" * 2001},
    ],
)
def test_bad_feedback_is_refused(client, body):  # noqa: F811
    assert client.post("/feed/v1/feedback", json=body).status_code == 422


def test_feedback_is_rate_limited(client, monkeypatch):  # noqa: F811
    monkeypatch.setitem(limits.RULES, "feedback", (2, 3600))
    codes = [
        client.post(
            "/feed/v1/feedback", json={"kind": "bug", "message": "x"}, headers=device(1)
        ).status_code
        for _ in range(3)
    ]
    assert codes == [204, 204, 429]
