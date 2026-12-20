"""The studio's civil calendar: today is the date in Europe/Madrid, never UTC."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

STUDIO_TIMEZONE = ZoneInfo("Europe/Madrid")


def studio_today(moment: datetime | None = None) -> date:
    """The calendar date of `moment` in the studio's timezone (Europe/Madrid).

    Without `moment`, the current instant is used. A naive datetime is taken as UTC.
    """
    instant = datetime.now(timezone.utc) if moment is None else moment
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(STUDIO_TIMEZONE).date()
