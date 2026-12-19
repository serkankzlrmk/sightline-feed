import sqlite3

import pytest

from app.source import SourceSchemaError
from app.sync import license_policy, make_quote, sync
from tests.conftest import report, write_source_db


def cards(feed):
    return {r["source_id"]: dict(r) for r in feed.execute("SELECT * FROM cards")}


def countries(feed, source_id):
    return [
        tuple(r)
        for r in feed.execute(
            "SELECT cc.name, cc.iso3 FROM card_countries cc JOIN cards c ON c.id = cc.card_id "
            "WHERE c.source_id = ? ORDER BY cc.rowid",
            [source_id],
        ).fetchall()
    ]


def last_run(feed):
    return dict(feed.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1").fetchone())


# --- make_quote ---------------------------------------------------------------


def test_quote_strips_sightline_header():
    assert make_quote("[REPORT: x | SOURCE: y]\nPeople fled.") == "People fled."


def test_quote_short_text_unchanged():
    assert make_quote("One sentence.  With   spaces.") == "One sentence. With spaces."


def test_quote_cuts_at_sentence_end():
    first = "The first sentence is long enough to keep on its own."
    text = first + " " + "Second sentence goes on and on " * 20
    assert make_quote(text, max_chars=80) == first


def test_quote_prefers_words_over_a_tiny_sentence():
    text = "Short. " + "then a long run of words " * 20
    assert make_quote(text, max_chars=80).endswith("…")


def test_quote_cuts_at_word_without_good_sentence_end():
    text = "word " * 100
    quote = make_quote(text, max_chars=50)
    assert quote.endswith("…") and len(quote) <= 51 and "wor…" not in quote


def test_quote_empty():
    assert make_quote(None) is None
    assert make_quote("[REPORT: only a header]") is None


def test_license_policy():
    assert license_policy("ACLED") == "link_only"
    assert license_policy("OCHA") == "full"
    assert license_policy(None) == "full"


# --- sync -----------------------------------------------------------------------


def test_sync_inserts_cards(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, countries=["Sudan", "Chad"]), report(2)])
    result = sync(feed, src)
    assert (result.seen, result.inserted, result.updated) == (2, 2, 0)
    card = cards(feed)["1"]
    assert card["source"] == "reliefweb"
    assert card["quote"] == "Fighting displaced 10,000 people."
    assert card["language"] == "en" and card["language_origin"] == "source"
    assert countries(feed, "1") == [("Sudan", "SDN"), ("Chad", "TCD")]
    assert last_run(feed)["status"] == "ok"


def test_sync_is_idempotent(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1), report(2)])
    sync(feed, src)
    before = cards(feed)
    result = sync(feed, src)
    assert (result.inserted, result.updated) == (0, 0)
    assert cards(feed) == before


def test_sync_updates_changed_cards(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1)])
    sync(feed, src)
    src.unlink()
    write_source_db(src, [report(1, title="Corrected title", countries=["Chad"])])
    result = sync(feed, src)
    assert (result.inserted, result.updated) == (0, 1)
    assert cards(feed)["1"]["title"] == "Corrected title"
    assert countries(feed, "1") == [("Chad", "TCD")]


def test_cards_survive_source_deletion(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1), report(2)])
    sync(feed, src)
    src.unlink()
    write_source_db(src, [report(2)])  # report 1 aged out of the source
    sync(feed, src)
    assert set(cards(feed)) == {"1", "2"}


def test_link_only_publisher_has_no_quote(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, source="ACLED")])
    sync(feed, src)
    card = cards(feed)["1"]
    assert card["license_policy"] == "link_only" and card["quote"] is None


def test_unknown_language_is_null(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, language="ot")])
    sync(feed, src)
    card = cards(feed)["1"]
    assert card["language"] is None and card["language_origin"] is None


def test_html_chunk_preferred_for_quote(feed, tmp_path):
    src = tmp_path / "src.db"
    chunks = [("pdf", 0, "Cover page junk."), ("html", 3, "The real lead.")]
    write_source_db(src, [report(1, chunks=chunks)])
    sync(feed, src)
    assert cards(feed)["1"]["quote"] == "The real lead."


def test_world_country_has_no_iso3(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, countries=["World"])])
    sync(feed, src)
    assert countries(feed, "1") == [("World", None)]


def test_schema_change_stops_sync_and_keeps_cards(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1)])
    sync(feed, src)
    conn = sqlite3.connect(src)
    conn.execute("DROP VIEW v_reports_dashboard")
    conn.commit()
    conn.close()
    with pytest.raises(SourceSchemaError):
        sync(feed, src)
    run = last_run(feed)
    assert run["status"] == "failed" and "v_reports_dashboard" in run["error"]
    assert set(cards(feed)) == {"1"}


def test_missing_source_is_recorded(feed, tmp_path):
    with pytest.raises(FileNotFoundError):
        sync(feed, tmp_path / "missing.db")
    assert last_run(feed)["status"] == "failed"


def test_sync_stores_and_updates_themes(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, themes=["Health", "Education"])])
    sync(feed, src)
    themes = lambda: [r[0] for r in feed.execute("SELECT name FROM card_themes ORDER BY rowid")]  # noqa: E731
    assert themes() == ["Health", "Education"]
    src.unlink()
    write_source_db(src, [report(1, themes=["Education"])])
    assert sync(feed, src).updated == 1
    assert themes() == ["Education"]


def test_sync_records_source_freshness(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(
        src,
        [
            report(1, ingested_at="2026-12-14T06:00:00+00:00"),
            report(2, ingested_at="2026-12-15T06:00:00+00:00"),
        ],
    )
    sync(feed, src)
    assert last_run(feed)["source_newest_at"] == "2026-12-15T06:00:00+00:00"


@pytest.mark.parametrize(
    ("raw", "starts"),
    [
        (
            "Description of the Event Date of event 22-11-2026 What happened, where and when? "
            "On 22 November 2026, heavy rainfall flooded the district.",
            "On 22 November 2026",
        ),
        (
            "Description of the Event Date when the trigger was met 19-11-2026 What happened, "
            "where and when? Since May 2026, Honduras has faced drought.",
            "Since May 2026",
        ),
        (
            "A. SITUATION ANALYSIS Description of the crisis The armed conflict began in April.",
            "The armed conflict",
        ),
        (
            "Scenario analysis When and where is the hazard expected to happen? Since 5 December "
            "2026, the service has monitored the storm.",
            "Since 5 December",
        ),
        (
            "Sources for data marked as Other NRCS field assessment Description The Nigerian Red "
            "Cross continues to respond.",
            "The Nigerian Red Cross",
        ),
        # ordinary openings are left alone, even when they mention a description
        ("The description of the event was unclear, officials said.", "The description"),
        ("Situation in the north remains tense.", "Situation in the north"),
    ],
)
def test_quote_drops_form_headings(raw, starts):
    assert make_quote(raw).startswith(starts)


# --- added_at -------------------------------------------------------------------


def test_added_at_is_the_ingest_time_in_utc(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(
        src,
        [
            report(1, ingested_at="2026-12-15T06:05:23.402633+00:00"),
            report(2, ingested_at="2026-12-15T09:05:00+03:00"),
            report(3, ingested_at="not a time"),
        ],
    )
    sync(feed, src)
    got = {k: v["added_at"] for k, v in cards(feed).items()}
    assert got == {"1": "2026-12-15T06:05:23Z", "2": "2026-12-15T06:05:00Z", "3": None}


def test_added_at_never_moves_once_set(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, ingested_at="2026-12-15T06:00:00+00:00")])
    sync(feed, src)
    src.unlink()
    # the source fetches the same report again later: it is not new to readers
    write_source_db(src, [report(1, ingested_at="2026-12-18T06:00:00+00:00")])
    result = sync(feed, src)
    assert cards(feed)["1"]["added_at"] == "2026-12-15T06:00:00Z"
    assert result.updated == 0


def test_cards_from_before_added_at_get_it_once(feed, tmp_path):
    src = tmp_path / "src.db"
    write_source_db(src, [report(1, ingested_at="2026-12-15T06:00:00+00:00")])
    sync(feed, src)
    feed.execute("UPDATE cards SET added_at = NULL")
    sync(feed, src)
    assert cards(feed)["1"]["added_at"] == "2026-12-15T06:00:00Z"
