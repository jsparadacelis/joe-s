"""Link rules shared by every context."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

_WHITESPACE = re.compile(r"\s")


def is_web_link(text: str) -> bool:
    """An absolute http(s) link with a host and no whitespace."""
    if _WHITESPACE.search(text):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)
