"""How a database value is written in the export: a JSON value and a CSV cell."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from backend.app.shared.clock import STUDIO_TIMEZONE

# A text cell that starts with one of these may be run as a formula by a spreadsheet.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def instant_text(moment: datetime) -> str:
    """ISO 8601 in the studio's timezone, with its offset. A naive instant is taken as UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(STUDIO_TIMEZONE).isoformat()


def json_value(value: Any) -> Any:
    """A JSON-serializable copy: ids and decimals as text, dates as ISO."""
    if isinstance(value, datetime):
        return instant_text(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value


def csv_cell(value: Any) -> str:
    """The text of a CSV cell. Text that could be taken as a formula gets a quote in front;
    real numbers (negative ones included) are written as they are."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(json_value(value), ensure_ascii=False)
    text = str(json_value(value))
    return f"'{text}" if text.startswith(_FORMULA_STARTS) else text
