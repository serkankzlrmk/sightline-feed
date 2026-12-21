"""Public feed endpoints."""

import hmac
import re
import sqlite3
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app import admin, feed, limits, source_health, summaries, verdicts, voters
from app.config import get_settings
from app.db import connect

router = APIRouter()

ISO3 = re.compile(r"^[A-Za-z]{3}$")
MAX_COUNTRIES = 50
MAX_THEMES = 25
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


def parse_themes(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    names = [t.strip() for t in raw.split(",") if t.strip()]
    if len(names) > MAX_THEMES or any(len(t) > 80 for t in names):
        raise HTTPException(422, "theme must be comma-separated theme names")
    return names or None


def parse_day(raw: str | None, name: str = "since") -> str | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise HTTPException(422, f"{name} must be a date: YYYY-MM-DD") from exc


def feed_page(
    db, response, *, countries, since, cursor, limit, themes=None, before=None, added_since=None
) -> dict:
    try:
        position = feed.Cursor.decode(cursor) if cursor else None
    except feed.InvalidCursor as exc:
        raise HTTPException(422, "invalid cursor") from exc
    cards, next_cursor = feed.list_cards(
        db,
        countries=countries,
        themes=themes,
        since=since,
        before=before,
        added_since=added_since,
        cursor=position,
        limit=limit,
    )
    response.headers["Cache-Control"] = FEED_CACHE
    return {
        "cards": cards,
        "next_cursor": next_cursor.encode() if next_cursor else None,
        "freshness": feed.freshness(db),
    }


Limit = Annotated[int, Query(ge=1, le=feed.MAX_LIMIT)]


@router.get("/feed/v1")
def get_feed(
    db: Db,
    response: Response,
    country: str | None = None,
    theme: str | None = None,
    since: str | None = None,
    before: str | None = None,
    new: bool = False,
    cursor: str | None = None,
    limit: Limit = feed.DEFAULT_LIMIT,
) -> dict:
    """Chronological feed, newest first.

    country: comma-separated ISO3 codes. theme: comma-separated theme names.
    since / before: YYYY-MM-DD, on the report's own UTC publication day (since inclusive,
    before exclusive), so ?since=D&before=D+1 is exactly day D.
    new: only reports that arrived in the last day (see /feed/v1/today).
    """
    return feed_page(
        db,
        response,
        countries=parse_countries(country),
        themes=parse_themes(theme),
        since=parse_day(since),
        before=parse_day(before, "before"),
        added_since=feed.today_cutoff() if new else None,
        cursor=cursor,
        limit=limit,
    )


def parse_after(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(422, "after must be an ISO date and time") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@router.get("/feed/v1/today")
def get_today(db: Db, response: Response, after: str | None = None) -> dict:
    """Reports that arrived in the last day: how many, and the top countries.

    after: ISO date and time; adds after_count, how many arrived since then.
    """
    # With after, the answer is a fresh check for new reports: never serve it from a cache.
    response.headers["Cache-Control"] = "no-store" if after else FEED_CACHE
    return feed.today(db, after=parse_after(after))


@router.get("/feed/v1/filters")
def get_filters(db: Db, response: Response, country: Annotated[str | None, Query()] = None) -> dict:
    """Countries and themes that have cards, with counts, plus data freshness.

    ?country=SDN,TCD limits themes to those with cards in these countries.
    """
    response.headers["Cache-Control"] = "public, max-age=300"
    options = feed.filter_options(db, parse_countries(country))
    return {**options, "freshness": feed.freshness(db)}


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


MAX_ITEMS = 200


@router.get("/feed/v1/items")
def get_items(db: Db, response: Response, ids: Annotated[str, Query(max_length=2600)]) -> dict:
    """Several cards by id, in the order given (a device's saved list)."""
    try:
        wanted = list(dict.fromkeys(int(x) for x in ids.split(",") if x.strip()))
    except ValueError:
        raise HTTPException(422, "ids must be numbers") from None
    if len(wanted) > MAX_ITEMS:
        raise HTTPException(422, f"at most {MAX_ITEMS} ids")
    response.headers["Cache-Control"] = FEED_CACHE
    return {"cards": feed.get_cards(db, wanted)}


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


def _existing_card(db: sqlite3.Connection, card_id: int) -> None:
    if not feed.card_exists(db, card_id):
        raise HTTPException(404, "card not found")


def _voter(device_id: str | None) -> str:
    if not voters.valid_device_id(device_id):
        raise HTTPException(400, "missing or invalid device id")
    return voters.voter_hash(device_id)


@router.put("/feed/v1/items/{card_id}/like")
def like(
    card_id: int, db: Db, request: Request, x_device_id: Annotated[str | None, Header()] = None
) -> dict:
    _existing_card(db, card_id)
    voter = _voter(x_device_id)
    limits.check("like", request, voter)
    count = feed.set_like(db, card_id, voter, liked=True)
    return {"liked": True, "like_count": count}


@router.delete("/feed/v1/items/{card_id}/like")
def unlike(
    card_id: int, db: Db, request: Request, x_device_id: Annotated[str | None, Header()] = None
) -> dict:
    _existing_card(db, card_id)
    voter = _voter(x_device_id)
    limits.check("like", request, voter)
    count = feed.set_like(db, card_id, voter, liked=False)
    return {"liked": False, "like_count": count}


class FeedbackIn(BaseModel):
    kind: Literal["language", "feature", "bug", "other"]
    message: str = Field(min_length=1, max_length=2000)


@router.post("/feed/v1/feedback", status_code=204)
def general_feedback(
    body: FeedbackIn,
    db: Db,
    request: Request,
    x_device_id: Annotated[str | None, Header()] = None,
) -> Response:
    """Anonymous free text: no device, address or contact is stored with it."""
    message = body.message.strip()
    if not message:
        raise HTTPException(422, "empty message")
    device = voters.voter_hash(x_device_id) if voters.valid_device_id(x_device_id) else None
    limits.check("feedback", request, device)
    db.execute("INSERT INTO feedback (kind, message) VALUES (?, ?)", [body.kind, message])
    return Response(status_code=204)


@router.post("/feed/v1/items/{card_id}/share", status_code=204)
def count_share(card_id: int, db: Db) -> Response:
    """Aggregate share counter: no record of who shared or where."""
    _existing_card(db, card_id)
    feed.count_metric(db, card_id, "share")
    return Response(status_code=204)


@router.post("/feed/v1/items/{card_id}/opened", status_code=204)
def source_opened(
    card_id: int, db: Db, request: Request, x_device_id: Annotated[str | None, Header()] = None
) -> Response:
    """The reader opened the official report: this unlocks feedback on its key facts."""
    _existing_card(db, card_id)
    voter = _voter(x_device_id)
    limits.check("opened", request, voter)
    verdicts.record_open(db, card_id, voter)
    return Response(status_code=204)


@router.post("/feed/v1/items/{card_id}/broken")
def report_broken_source(
    card_id: int, db: Db, request: Request, x_device_id: Annotated[str | None, Header()] = None
) -> dict:
    """Reader reported the source link as broken/404; record and run a lazy HEAD check."""
    _existing_card(db, card_id)
    voter = _voter(x_device_id)
    limits.check("broken", request, voter)
    return source_health.report_broken(db, card_id, voter)


class VerdictIn(BaseModel):
    verdict: Literal["correct", "wrong"]
    note: str | None = Field(default=None, max_length=1000)


@router.put("/feed/v1/items/{card_id}/verdict")
def verdict(
    card_id: int,
    body: VerdictIn,
    db: Db,
    request: Request,
    x_device_id: Annotated[str | None, Header()] = None,
) -> dict:
    _existing_card(db, card_id)
    voter = _voter(x_device_id)
    limits.check("verdict", request, voter)
    try:
        return verdicts.cast(db, card_id, voter, body.verdict, body.note)
    except verdicts.VerdictError as exc:
        status = 404 if str(exc) == "no_summary" else 409
        raise HTTPException(status, str(exc)) from None


def _summarizable(db: sqlite3.Connection, card_id: int) -> None:
    allowed = feed.summary_allowed(db, card_id)
    if allowed is None:
        raise HTTPException(404, "card not found")
    if not allowed:
        raise HTTPException(403, "the source licence does not allow summaries")


@router.get("/feed/v1/items/{card_id}/summary")
def get_summary(card_id: int, db: Db, response: Response) -> dict:
    _summarizable(db, card_id)
    response.headers["Cache-Control"] = "no-store"
    return summaries.get_summary(db, card_id)


@router.post("/feed/v1/items/{card_id}/summary", response_model=None)
def make_summary(
    card_id: int, db: Db, request: Request, x_device_id: Annotated[str | None, Header()] = None
) -> dict | JSONResponse:
    """Return the stored capsule, or generate it once (others wait for the same one).

    status: published | generating (ask again shortly) | failed | quota | unavailable.
    Only a request that may start a generation counts against the rate limit.
    """
    _summarizable(db, card_id)
    if summaries.get_summary(db, card_id)["status"] in ("none", "failed"):
        device = voters.voter_hash(x_device_id) if voters.valid_device_id(x_device_id) else None
        limits.check("summary", request, device)
    settings = get_settings()
    no_store = {"Cache-Control": "no-store"}
    try:
        provider = summaries.make_provider(settings)
        result = summaries.request_summary(db, card_id, settings, provider)
    except summaries.QuotaReached:
        return JSONResponse({"status": "quota", "capsule": None}, 503, headers=no_store)
    except summaries.SummaryError:
        return JSONResponse({"status": "unavailable", "capsule": None}, 503, headers=no_store)
    if result.get("status") == "failed":
        try:
            if source_health.lazy_check_source(db, card_id) == "removed":
                result = {**result, "source_status": "removed"}
        except Exception:
            pass
    return JSONResponse(result, headers=no_store)


# ---- Admin --------------------------------------------------------------------------------
# Not linked from the app. A long token in the Authorization header; failed tries are limited.

MIN_ADMIN_TOKEN = 32


def require_admin(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    token = get_settings().admin_token
    if len(token) < MIN_ADMIN_TOKEN:
        raise HTTPException(404, "not found")  # panel switched off
    if limits.over("admin", request):
        raise HTTPException(429, "too many requests", headers={"Retry-After": "3600"})
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), token.encode()):
        limits.check("admin", request)
        raise HTTPException(401, "wrong token")


Admin = Annotated[None, Depends(require_admin)]


@router.get("/admin/v1/me")
def admin_me(_: Admin) -> dict:
    return {"ok": True}


@router.get("/admin/v1/flagged")
def admin_flagged(_: Admin, db: Db) -> dict:
    return {"items": admin.flagged(db)}


@router.post("/admin/v1/flagged/{card_id}/{action}", status_code=204)
def admin_flagged_action(
    card_id: int, action: Literal["restore", "regenerate", "remove"], _: Admin, db: Db
) -> Response:
    done = {"restore": admin.restore, "regenerate": admin.regenerate, "remove": admin.remove}[
        action
    ](db, card_id)
    if not done:
        raise HTTPException(404, "nothing to change")
    return Response(status_code=204)


class NotificationIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=240)
    audience: Literal["all", "country"] = "all"
    country: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


@router.get("/admin/v1/notifications")
def admin_notifications(_: Admin, db: Db) -> dict:
    return {"items": admin.list_notifications(db)}


@router.post("/admin/v1/notifications", status_code=201)
def admin_send(payload: NotificationIn, _: Admin, db: Db) -> dict:
    title, body = payload.title.strip(), payload.body.strip()
    if not title or not body:
        raise HTTPException(422, "title and text are required")
    if (payload.audience == "country") != (payload.country is not None):
        raise HTTPException(422, "a country goes with the country audience only")
    return admin.create_notification(
        db,
        kind="manual",
        title=title,
        body=body,
        audience=payload.audience,
        country=payload.country,
    )


@router.get("/admin/v1/broken")
def admin_broken(_: Admin, db: Db) -> dict:
    return {"items": admin.broken_cards(db)}


@router.post("/admin/v1/broken/{card_id}/{action}", status_code=204)
def admin_broken_action(
    card_id: int, action: Literal["hide", "mark_removed", "restore"], _: Admin, db: Db
) -> Response:
    done = {
        "hide": admin.hide_card,
        "mark_removed": admin.mark_source_removed,
        "restore": admin.restore_card,
    }[action](db, card_id)
    if not done:
        raise HTTPException(404, "nothing to change")
    return Response(status_code=204)


@router.get("/admin/v1/switches")
def admin_switches(_: Admin, db: Db) -> dict:
    return admin.get_switches(db)


@router.put("/admin/v1/switches")
def admin_set_switches(values: dict[str, bool], _: Admin, db: Db) -> dict:
    return admin.set_switches(db, values)
