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
    "summary": (20, 3600),  # new generations only; stored capsules are free
    "feedback": (5, 3600),
}
IP_FACTOR = 5
MAX_KEYS = 50_000

_hits: dict[tuple[str, str], deque[float]] = {}
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _hits.clear()


def client_ip(request: Request) -> str:
    """The caller's address. Our own web server (on this host) passes the reader's address
    in x-feed-client-ip; anyone else's header is ignored."""
    host = request.client.host if request.client else ""
    forwarded = request.headers.get("x-feed-client-ip", "")
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "testclient"
    return forwarded.strip()[:64] if local and forwarded else host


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
