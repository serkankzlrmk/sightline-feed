"""Push notifications. Sending is wired to Firebase Cloud Messaging in a later step; until then
every notification is stored and marked 'not_configured', so the admin panel works end to end."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome:
    status: str  # 'sent', 'failed' or 'not_configured'
    error: str | None = None


def topic_for(audience: str, country: str | None) -> str:
    """FCM topic: everyone is on 'all'; followers of a country are on 'country-XXX'."""
    return f"country-{country}" if audience == "country" and country else "all"


def send(title: str, body: str, audience: str, country: str | None) -> Outcome:
    return Outcome("not_configured", "push sending is not set up yet")
