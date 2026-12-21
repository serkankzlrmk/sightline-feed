"""In-memory rate limits per device and per client IP (one process, so memory is enough).

A device id is free to mint, so every limit also applies per IP, with more room
because several people can share one address (offices, mobile carriers).
"""

import ipaddress
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

# bucket: (requests per device, window in seconds). Per IP it is IP_FACTOR times that.
RULES: dict[str, tuple[int, int]] = {
    "like": (60, 60),
    "opened": (120, 3600),
    "verdict": (30, 3600),
    "broken": (20, 3600),
    "summary": (20, 3600),  # new generations only; stored capsules are free
    "feedback": (5, 3600),
    "admin": (2, 3600),  # failed admin logins only: 10 per IP per hour
}
IP_FACTOR = 5
MAX_KEYS = 50_000

_hits: dict[tuple[str, str], deque[float]] = {}
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _hits.clear()


def _trusted(host: str) -> bool:
    if host == "testclient":
        return True
    from app.config import get_settings  # late: tests change settings per test

    try:
        address = ipaddress.ip_address(host)
        return any(
            address in ipaddress.ip_network(net, strict=False)
            for net in get_settings().trusted_proxies
        )
    except ValueError:
        return False


def client_ip(request: Request) -> str:
    """The caller's address. Our own web server passes the reader's address in
    x-feed-client-ip; the header is ignored from anyone not in trusted_proxies."""
    host = request.client.host if request.client else ""
    forwarded = request.headers.get("x-feed-client-ip", "")
    return forwarded.strip()[:64] if forwarded and _trusted(host) else host


def over(bucket: str, request: Request) -> bool:
    """True when the caller's IP is already at the bucket's limit (records nothing)."""
    limit, window = RULES[bucket]
    now = time.monotonic()
    with _lock:
        hits = _hits.get((bucket, "ip:" + client_ip(request)), deque())
        return sum(1 for t in hits if t > now - window) >= limit * IP_FACTOR


def _take(key: tuple[str, str], limit: int, window: int, now: float) -> float:
    """Record a hit; return 0 if allowed, else seconds until the next one is."""
    hits = _hits.setdefault(key, deque())
    while hits and hits[0] <= now - window:
        hits.popleft()
    if len(hits) >= limit:
        return hits[0] + window - now
    hits.append(now)
    return 0.0


def check(bucket: str, request: Request, device_key: str | None = None) -> None:
    """Raise 429 (with Retry-After) when the device or the IP is over the bucket's limit."""
    limit, window = RULES[bucket]
    now = time.monotonic()
    keys = [((bucket, "ip:" + client_ip(request)), limit * IP_FACTOR)]
    if device_key:
        keys.append(((bucket, "dev:" + device_key), limit))
    with _lock:
        if len(_hits) > MAX_KEYS:
            _hits.clear()  # crude, but bounded; limits restart rather than memory growing
        for key, key_limit in keys:
            wait = _take(key, key_limit, window, now)
            if wait:
                raise HTTPException(
                    429, "too many requests", headers={"Retry-After": str(int(wait) + 1)}
                )
