"""People in the export: nobody is named by their Supabase Auth subject."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def replace_subjects(value: Any, emails_by_subject: Mapping[str, str]) -> Any:
    """A copy of a JSON value where every string equal to a member's Auth subject is that
    member's email. Text that merely contains a subject is left alone."""
    if isinstance(value, str):
        return emails_by_subject.get(value, value)
    if isinstance(value, dict):
        return {key: replace_subjects(item, emails_by_subject) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_subjects(item, emails_by_subject) for item in value]
    return value
