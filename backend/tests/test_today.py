from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.sync import sync
from tests.conftest import report, write_source_db


def ago(**delta) -> str:
    return (datetime.now(UTC) - timedelta(**delta)).isoformat()


@pytest.fixture
def client(tmp_path, monkeypatch):
    src, db = tmp_path / "src.db", tmp_path / "feed.db"
    write_source_db(
        src,
        [
            report(1, countries=["Sudan"], ingested_at=ago(hours=2)),
            report(2, countries=["Sudan", "Chad"], ingested_at=ago(hours=3)),
            report(3, countries=["Yemen"], ingested_at=ago(hours=25)),
            report(4, countries=["World"], ingested_at=ago(hours=5)),
            report(5, countries=["Chad"], ingested_at=ago(days=3)),
        ],
    )
    monkeypatch.setattr(main.settings, "source_db_path", src)
    monkeypatch.setattr(main.settings, "db_path", db)
    with TestClient(main.app) as c:
        conn = connect(db)
        sync(conn, src)
        conn.close()
        yield c


def test_today_counts_the_last_day(client):
    body = client.get("/feed/v1/today").json()
    assert body["count"] == 4  # the report from three days ago is not today
    # most reports first; "World" has no country code and is left out
    assert [(c["iso3"], c["count"]) for c in body["countries"]] == [
        ("SDN", 2),
        ("TCD", 1),
        ("YEM", 1),
    ]
    assert body["newest_added_at"].endswith("Z")


def test_new_filter_shows_only_todays_reports(client):
    cards = client.get("/feed/v1", params={"new": "true"}).json()["cards"]
    assert sorted(c["title"] for c in cards) == ["Report 1", "Report 2", "Report 3", "Report 4"]
    assert all(c["added_at"] for c in cards)
    assert len(client.get("/feed/v1").json()["cards"]) == 5


def test_new_filter_combines_with_country(client):
    cards = client.get("/feed/v1", params={"new": "true", "country": "TCD"}).json()["cards"]
    assert [c["title"] for c in cards] == ["Report 2"]


def test_today_is_empty_when_nothing_arrived(tmp_path, monkeypatch):
    src, db = tmp_path / "src.db", tmp_path / "feed.db"
    write_source_db(src, [report(1, ingested_at=ago(days=4))])
    monkeypatch.setattr(main.settings, "source_db_path", src)
    monkeypatch.setattr(main.settings, "db_path", db)
    with TestClient(main.app) as c:
        conn = connect(db)
        sync(conn, src)
        conn.close()
        assert c.get("/feed/v1/today").json() == {
            "count": 0,
            "after_count": None,
            "since": c.get("/feed/v1/today").json()["since"],
            "newest_added_at": None,
            "countries": [],
        }


def test_after_counts_reports_since_a_moment(client):
    body = client.get("/feed/v1/today", params={"after": ago(hours=4)}).json()
    assert body["after_count"] == 2  # the reports from two and three hours ago
    stamp = client.get("/feed/v1/today").json()["newest_added_at"]
    assert client.get("/feed/v1/today", params={"after": stamp}).json()["after_count"] == 0
    assert client.get("/feed/v1/today").json()["after_count"] is None


def test_after_must_be_a_time(client):
    assert client.get("/feed/v1/today", params={"after": "soon"}).status_code == 422
