"""Safe action labels for the audit trail shared by the transition use cases."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from backend.app.shared.text import is_storable

UNKNOWN_ACTION = "unknown"


def safe_action(action: Any, known: Iterable[str]) -> str:
    """A trimmed, storable and bounded audit label: only known actions are kept."""
    if not isinstance(action, str):
        return UNKNOWN_ACTION
    text = action.strip()
    if not text or not is_storable(text) or text not in known:
        return UNKNOWN_ACTION
    return text
