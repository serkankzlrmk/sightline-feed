import sqlite3

import pytest

from app import main, voters
from app.db import connect
from tests.test_api import client  # noqa: F401  (fixture)

DEVICE_A = "0b7e7c8e-3f1a-4c2b-9d4e-5a6b7c8d9e0f"
DEVICE_B = "1c8f8d9f-4a2b-4d3c-8e5f-6b7c8d9e0f1a"


@pytest.fixture(autouse=True)
def secret(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "voter_secret", "")
    monkeypatch.setattr(main.settings, "voter_secret_path", tmp_path / "voter-secret")
    voters._secret.cache_clear()
    yield
    voters._secret.cache_clear()


def like(api, card_id, device, method="put"):
    return getattr(api, method)(f"/feed/v1/items/{card_id}/like", headers={"X-Device-Id": device})


def test_like_counts_once_per_device(client):  # noqa: F811
    assert client.get("/feed/v1/items/1").json()["like_count"] == 0
    assert like(client, 1, DEVICE_A).json() == {"liked": True, "like_count": 1}
    assert like(client, 1, DEVICE_A).json()["like_count"] == 1  # idempotent
    assert like(client, 1, DEVICE_B).json()["like_count"] == 2
    assert like(client, 1, DEVICE_A, "delete").json() == {"liked": False, "like_count": 1}
    cards = {c["id"]: c for c in client.get("/feed/v1").json()["cards"]}
    assert cards[1]["like_count"] == 1
    assert cards[2]["like_count"] == 0


def test_only_a_hash_is_stored(client, tmp_path):  # noqa: F811
    like(client, 1, DEVICE_A)
    stored = connect(main.settings.db_path).execute("SELECT voter_hash FROM likes").fetchall()
    assert len(stored) == 1 and DEVICE_A not in stored[0][0] and len(stored[0][0]) == 64
    secret_file = tmp_path / "voter-secret"
    assert secret_file.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("device", [None, "", "not-a-uuid", DEVICE_A.upper(), "x" * 500])
def test_bad_device_id_is_rejected(client, device):  # noqa: F811
    headers = {} if device is None else {"X-Device-Id": device}
    assert client.put("/feed/v1/items/1/like", headers=headers).status_code == 400


def test_unknown_card(client):  # noqa: F811
    assert like(client, 999, DEVICE_A).status_code == 404
    assert client.post("/feed/v1/items/999/share").status_code == 404


def test_share_is_an_aggregate_count(client):  # noqa: F811
    assert client.post("/feed/v1/items/1/share").status_code == 204
    client.post("/feed/v1/items/1/share")
    conn = sqlite3.connect(main.settings.db_path)
    rows = conn.execute("SELECT metric, count FROM card_daily_stats WHERE card_id = 1").fetchall()
    assert rows == [("share", 2)]
