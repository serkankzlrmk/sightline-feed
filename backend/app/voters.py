"""Anonymous voters. The client sends a random device id; only an HMAC of it is stored.

No IP addresses, accounts or device fingerprints are kept. The hash cannot be turned
back into the device id without the server secret.
"""

import hashlib
import hmac
import os
import re
import secrets
from functools import lru_cache

from app.config import get_settings

DEVICE_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def valid_device_id(value: str | None) -> bool:
    return bool(value and DEVICE_ID.match(value))


@lru_cache
def _secret() -> bytes:
    settings = get_settings()
    if settings.voter_secret:
        return settings.voter_secret.encode()
    path = settings.voter_secret_path
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return path.read_text().strip().encode()


def voter_hash(device_id: str) -> str:
    return hmac.new(_secret(), device_id.encode(), hashlib.sha256).hexdigest()
