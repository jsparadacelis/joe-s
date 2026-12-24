"""Injected clock helpers for the tasks context (Europe/Madrid civil calendar)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def current_moment(clock: Callable[[], datetime]) -> datetime:
    """An aware instant from the injected clock; a naive datetime is taken as UTC."""
    moment = clock()
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)
