"""Timezone, week-boundary and interval helpers used by scheduling/reporting."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc


def ensure_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime.

    SQLite drops timezone information; values written by this application are
    always UTC, so a naive value is interpreted as UTC.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def now_utc() -> datetime:
    return datetime.now(UTC)


def get_zone(name: str | None, fallback: str = "Asia/Tehran") -> ZoneInfo:
    try:
        return ZoneInfo(name or fallback)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return ZoneInfo(fallback)


def local_date(dt: datetime, tz_name: str) -> date:
    return ensure_utc(dt).astimezone(get_zone(tz_name)).date()


def combine_local(day: date, local_time: time, tz_name: str) -> datetime:
    """Convert a wall-clock date/time in ``tz_name`` to an aware UTC datetime."""
    zone = get_zone(tz_name)
    return datetime.combine(day, local_time, tzinfo=zone).astimezone(UTC)


def week_bounds(anchor: date, week_start_day: int = 6) -> tuple[date, date]:
    """Return Monday-based? No — configurable.

    ``week_start_day`` uses Python's weekday convention (Monday=0 … Sunday=6).
    The returned range is inclusive.
    """
    week_start_day = max(0, min(6, week_start_day))
    delta = (anchor.weekday() - week_start_day) % 7
    start = anchor - timedelta(days=delta)
    return start, start + timedelta(days=6)


def date_range(start: date, end: date) -> list[date]:
    if end < start:
        return []
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return ensure_utc(a_start) < ensure_utc(b_end) and ensure_utc(a_end) > ensure_utc(b_start)


def format_utc(dt: datetime) -> str:
    return ensure_utc(dt).isoformat().replace("+00:00", "Z")


def add_minutes(dt: datetime, minutes: int) -> datetime:
    return ensure_utc(dt) + timedelta(minutes=minutes)
