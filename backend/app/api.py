"""Public feed endpoints."""

import re
import sqlite3
from collections.abc import Iterator
from datetime import date
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse

from app import feed
from app.config import get_settings
from app.db import connect

router = APIRouter()

ISO3 = re.compile(r"^[A-Za-z]{3}$")
MAX_COUNTRIES = 50
FEED_CACHE = "public, max-age=60"  # same response for everyone: personalization is on device


def get_db() -> Iterator[sqlite3.Connection]:
    conn = connect(get_settings().db_path)
    try:
        yield conn
    finally:
        conn.close()


Db = Annotated[sqlite3.Connection, Depends(get_db)]


def parse_countries(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    codes = [c.strip() for c in raw.split(",") if c.strip()]
    if len(codes) > MAX_COUNTRIES or not all(ISO3.match(c) for c in codes):
        raise HTTPException(422, "country must be comma-separated ISO3 codes")
    return [c.upper() for c in codes] or None


def parse_since(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise HTTPException(422, "since must be a date: YYYY-MM-DD") from exc


def feed_page(db, response, *, countries, since, cursor, limit) -> dict:
    try:
        position = feed.Cursor.decode(cursor) if cursor else None
    except feed.InvalidCursor as exc:
        raise HTTPException(422, "invalid cursor") from exc
    cards, next_cursor = feed.list_cards(
        db, countries=countries, since=since, cursor=position, limit=limit
    )
    response.headers["Cache-Control"] = FEED_CACHE
    return {
        "cards": cards,
        "next_cursor": next_cursor.encode() if next_cursor else None,
        "last_sync": feed.last_sync(db),
    }


Limit = Annotated[int, Query(ge=1, le=feed.MAX_LIMIT)]


@router.get("/feed/v1")
def get_feed(
    db: Db,
    response: Response,
    country: str | None = None,
    since: str | None = None,
    cursor: str | None = None,
    limit: Limit = feed.DEFAULT_LIMIT,
) -> dict:
    """Chronological feed, newest first. `country` = comma-separated ISO3 codes."""
    return feed_page(
        db,
        response,
        countries=parse_countries(country),
        since=parse_since(since),
        cursor=cursor,
        limit=limit,
    )


@router.get("/feed/v1/countries/{iso3}")
def get_country_feed(
    iso3: str,
    db: Db,
    response: Response,
    cursor: str | None = None,
    limit: Limit = feed.DEFAULT_LIMIT,
) -> dict:
    """Sub-feed for one country."""
    return feed_page(
        db, response, countries=parse_countries(iso3), since=None, cursor=cursor, limit=limit
    )


@router.get("/feed/v1/items/{card_id}")
def get_item(card_id: int, db: Db, response: Response) -> dict:
    card = feed.get_card(db, card_id)
    if card is None:
        raise HTTPException(404, "card not found")
    response.headers["Cache-Control"] = FEED_CACHE
    return card


@router.get("/r/{card_id}")
def redirect_to_source(card_id: int, db: Db) -> RedirectResponse:
    """Count the click, then send the reader to the official source."""
    url = feed.get_source_url(db, card_id)
    if not url or urlsplit(url).scheme not in ("http", "https"):
        raise HTTPException(404, "no source link")
    feed.count_metric(db, card_id, "source_click")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})
