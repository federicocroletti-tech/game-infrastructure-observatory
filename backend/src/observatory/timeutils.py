"""UTC time helpers. Every timestamp handled by the application is timezone-aware UTC."""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Return ``value`` converted to UTC, rejecting naive datetimes instead of guessing."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("naive datetimes are not accepted: a timezone is required")
    return value.astimezone(UTC)


def parse_iso8601(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp coming from an external source into an aware UTC datetime.

    Raises ``ValueError`` for malformed or naive values: guessing a timezone would silently
    shift incident timelines.
    """
    if not value:
        return None
    return ensure_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def age_seconds(value: datetime | None, now: datetime) -> float | None:
    if value is None:
        return None
    return max(0.0, (now - value).total_seconds())
