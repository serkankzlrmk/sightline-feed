import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.sync import sync
from tests.conftest import report, write_source_db

REPORTS = [
    report(1, date="2026-12-10", countries=["Sudan"], themes=["Health", "Food and Nutrition"]),
    report(2, date="2026-12-12", countries=["Chad"], themes=["Education"]),
    report(3, date="2026-12-12", countries=["Sudan", "Chad"]),
    report(4, date="2026-12-14", countries=["World"], source="ACLED"),
    report(5, date="2026-12-14", countries=["Yemen"], url="javascript:alert(1)"),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    src, db = tmp_path / "src.db", tmp_path / "feed.db"
    write_source_db(src, REPORTS)
    monkeypatch.setattr(main.settings, "source_db_path", src)
    monkeypatch.setattr(main.settings, "db_path", db)
    with TestClient(main.app, follow_redirects=False) as c:  # startup creates the schema
        conn = connect(db)
        sync(conn, src)
        conn.close()
        yield c


def ids(body):
    return [c["id"] for c in body["cards"]]


def source_ids(client, body):
    return [client.get(f"/feed/v1/items/{i}").json()["title"].split()[-1] for i in ids(body)]


def test_feed_is_newest_first(client):
    body = client.get("/feed/v1").json()
    dates = [c["published_at"] for c in body["cards"]]
    assert dates == sorted(dates, reverse=True)
    assert len(body["cards"]) == 5
    assert body["next_cursor"] is None
    assert body["freshness"]["data_as_of"] == "2026-12-15T06:00:00+00:00"
    assert body["freshness"]["synced_at"]


def test_feed_cache_header(client):
    assert client.get("/feed/v1").headers["cache-control"] == "public, max-age=60"


def test_paging_covers_everything_once(client):
    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        body = client.get("/feed/v1", params=params).json()
        seen += ids(body)
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert len(seen) == 5 and len(set(seen)) == 5


def test_country_filter(client):
    sudan = source_ids(client, client.get("/feed/v1", params={"country": "sdn"}).json())
    assert sorted(sudan) == ["1", "3"]
    both = source_ids(client, client.get("/feed/v1", params={"country": "SDN,TCD"}).json())
    assert sorted(both) == ["1", "2", "3"]


def test_country_sub_feed(client):
    body = client.get("/feed/v1/countries/TCD").json()
    assert sorted(source_ids(client, body)) == ["2", "3"]


def test_since_filter(client):
    body = client.get("/feed/v1", params={"since": "2026-12-12"}).json()
    assert all(c["published_at"] >= "2026-12-12" for c in body["cards"])
    assert len(body["cards"]) == 4


@pytest.mark.parametrize(
    "params",
    [
        {"country": "SUDAN"},
        {"country": "SD"},
        {"since": "yesterday"},
        {"cursor": "%%%"},
        {"limit": 500},
    ],
)
def test_bad_params_are_rejected(client, params):
    assert client.get("/feed/v1", params=params).status_code == 422


def test_item_shape(client):
    card_id = ids(client.get("/feed/v1", params={"country": "SDN"}).json())[0]
    card = client.get(f"/feed/v1/items/{card_id}").json()
    assert card["countries"][0]["iso3"] in {"SDN", "TCD"}
    assert card["source_redirect"] == f"/r/{card_id}"
    assert card["quote"] and card["summary_available"] is True


def test_link_only_card_has_no_quote_or_summary(client):
    card = next(
        c for c in client.get("/feed/v1").json()["cards"] if c["license_policy"] == "link_only"
    )
    assert card["quote"] is None and card["summary_available"] is False


def test_missing_item_is_404(client):
    assert client.get("/feed/v1/items/99999").status_code == 404


def test_redirect_counts_click(client):
    card_id = ids(client.get("/feed/v1", params={"country": "SDN"}).json())[0]
    for _ in range(2):
        resp = client.get(f"/r/{card_id}")
        assert resp.status_code == 302
        assert resp.headers["location"].startswith("https://reliefweb.int/node/")
    conn = connect(main.settings.db_path)
    count = conn.execute(
        "SELECT count FROM card_daily_stats WHERE card_id = ? AND metric = 'source_click'",
        [card_id],
    ).fetchone()[0]
    conn.close()
    assert count == 2


def test_redirect_refuses_non_http_links(client):
    yemen = ids(client.get("/feed/v1", params={"country": "YEM"}).json())[0]
    assert client.get(f"/r/{yemen}").status_code == 404


def test_theme_filter(client):
    body = client.get("/feed/v1", params={"theme": "Food and Nutrition"}).json()
    assert source_ids(client, body) == ["1"]
    assert body["cards"][0]["themes"] == ["Health", "Food and Nutrition"]
    both = client.get("/feed/v1", params={"theme": "Education,Food and Nutrition"}).json()
    assert sorted(source_ids(client, both)) == ["1", "2"]


def test_theme_and_country_combine(client):
    body = client.get("/feed/v1", params={"theme": "Health", "country": "TCD"}).json()
    assert sorted(source_ids(client, body)) == ["3"]


def test_filters_endpoint(client):
    body = client.get("/feed/v1/filters").json()
    countries = {c["iso3"]: c["count"] for c in body["countries"]}
    assert countries == {"SDN": 2, "TCD": 2, "YEM": 1}  # "World" has no ISO3: not listed
    themes = {t["name"]: t["count"] for t in body["themes"]}
    assert themes == {"Health": 4, "Food and Nutrition": 1, "Education": 1}
    assert body["freshness"]["data_as_of"]


def test_freshness_is_null_before_any_sync(tmp_path, monkeypatch):
    monkeypatch.setattr(main.settings, "db_path", tmp_path / "empty.db")
    with TestClient(main.app) as c:
        assert c.get("/feed/v1").json()["freshness"] == {"data_as_of": None, "synced_at": None}


def test_themes_follow_chosen_countries(client):
    def themes(q):
        return {t["name"]: t["count"] for t in client.get(f"/feed/v1/filters{q}").json()["themes"]}

    # report 1: Sudan (Health, Food); 2: Chad (Education); 3: Sudan+Chad (Health by default)
    assert themes("?country=SDN") == {"Health": 2, "Food and Nutrition": 1}
    assert themes("?country=TCD") == {"Education": 1, "Health": 1}
    assert themes("?country=SDN,TCD") == {"Health": 2, "Food and Nutrition": 1, "Education": 1}
    assert themes("?country=YEM") == {"Health": 1}
    assert themes("?country=FRA") == {}
    assert client.get("/feed/v1/filters?country=xx1").status_code == 422


def test_items_by_ids_keep_order_and_skip_missing(client):
    all_ids = ids(client.get("/feed/v1").json())
    wanted = [all_ids[2], 99999, all_ids[0], all_ids[2]]
    body = client.get("/feed/v1/items", params={"ids": ",".join(map(str, wanted))}).json()
    assert ids(body) == [all_ids[2], all_ids[0]]
    assert body["cards"][0]["countries"]


def test_items_by_ids_rejects_bad_input(client):
    assert client.get("/feed/v1/items", params={"ids": "1,x"}).status_code == 422
    too_many = ",".join(str(i) for i in range(1, 202))
    assert client.get("/feed/v1/items", params={"ids": too_many}).status_code == 422
    assert client.get("/feed/v1/items", params={"ids": ""}).json() == {"cards": []}


# ---- Date filter: the report's own UTC day, not when it reached us ------------------------

TODAY, YESTERDAY = "2026-12-19", "2026-12-18"
FETCHED_TODAY = "2026-12-19T06:05:00+00:00"

DATED = [
    # Dated yesterday, fetched today: belongs to Yesterday, not Today.
    report(1, date=YESTERDAY, ingested_at=FETCHED_TODAY),
    report(2, date=TODAY, ingested_at=FETCHED_TODAY),
    # A timestamp late on 18 Dec in New York is 19 Dec in UTC.
    report(3, date="2026-12-18T23:30:00-05:00", ingested_at=FETCHED_TODAY),
    report(4, date="2026-12-18T09:00:00+00:00", ingested_at=FETCHED_TODAY),
    report(5, date="2026-12-17", ingested_at="2026-12-17T12:05:00+00:00"),
    report(6, date="2026-12-13", ingested_at="2026-12-13T12:05:00+00:00"),
    report(7, date="2026-12-12", ingested_at="2026-12-12T12:05:00+00:00"),
    report(8, date=None, ingested_at=FETCHED_TODAY),
]


@pytest.fixture
def dated(tmp_path, monkeypatch):
    src, db = tmp_path / "src.db", tmp_path / "feed.db"
    write_source_db(src, DATED)
    monkeypatch.setattr(main.settings, "source_db_path", src)
    monkeypatch.setattr(main.settings, "db_path", db)
    with TestClient(main.app, follow_redirects=False) as c:
        conn = connect(db)
        sync(conn, src)
        conn.close()
        yield c


def dated_ids(client, **params):
    body = client.get("/feed/v1", params=params).json()
    return sorted(source_ids(client, body), key=int)


def test_today_is_reports_dated_today(dated):
    assert dated_ids(dated, since=TODAY) == ["2", "3"]


def test_yesterday_is_exactly_yesterday(dated):
    assert dated_ids(dated, since=YESTERDAY, before=TODAY) == ["1", "4"]


def test_fetched_today_but_dated_yesterday_is_not_today(dated):
    assert "1" not in dated_ids(dated, since=TODAY)
    assert "1" in dated_ids(dated, since=YESTERDAY, before=TODAY)


def test_past_3_days_and_week_include_today(dated):
    assert dated_ids(dated, since="2026-12-17") == ["1", "2", "3", "4", "5"]
    assert dated_ids(dated, since="2026-12-13") == ["1", "2", "3", "4", "5", "6"]


def test_any_time_has_no_date_filter(dated):
    assert dated_ids(dated) == [str(i) for i in range(1, 9)]


def test_bad_before_is_rejected(dated):
    assert dated.get("/feed/v1", params={"before": "today"}).status_code == 422
