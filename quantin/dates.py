"""Date handling. Kept in one place because date bugs are where look-ahead leaks hide."""

from __future__ import annotations

from datetime import date, datetime, timedelta


def parse_date(value) -> date | None:
    """Parse an SEC date. Accepts unpadded forms such as '2023-9-5'.

    TradingAgents shipped a leak (v0.7.1) where an unpadded date compared as a
    string sorted after padded ones. Parsing to a real date removes that class
    of bug: we never compare dates as text.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parts = str(value).strip()[:10].split("-")
    if len(parts) != 3:
        raise ValueError(f"not a date: {value!r}")
    year, month, day = (int(p) for p in parts)
    return date(year, month, day)


def knowable_on(filed: date) -> date:
    """First day a filing can be acted on.

    The SEC records a filing date, not a time. A 10-K filed at 5pm can't
    inform a decision that day, so a filing dated F is treated as knowable
    from F + 1 day. Every as-of query uses this, never `filed` directly.
    """
    return filed + timedelta(days=1)
