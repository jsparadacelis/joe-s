"""Ids that reach the adapters from the URL or the body."""

from __future__ import annotations

from uuid import UUID


def is_uuid(text: object) -> bool:
    """Anything that is not a uuid simply finds nothing (instead of a database error)."""
    if not isinstance(text, str):
        return False
    try:
        UUID(text)
    except ValueError:
        return False
    return True
