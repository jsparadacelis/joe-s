"""Safe action labels for the audit trail shared by the transition use cases."""

from typing import Any

import pytest

from backend.app.audit.application.action_label import UNKNOWN_ACTION, safe_action

KNOWN = ("start", "finish", "return", "reopen", "discard")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("start", "start"),
        ("  finish  ", "finish"),
        ("", UNKNOWN_ACTION),
        ("   ", UNKNOWN_ACTION),
        ("unknown-but-safe", UNKNOWN_ACTION),
        (None, UNKNOWN_ACTION),
        (12, UNKNOWN_ACTION),
        ("a\x00b", UNKNOWN_ACTION),
        ("\ud800", UNKNOWN_ACTION),
        ("x" * 100_000, UNKNOWN_ACTION),
    ],
)
def test_only_known_actions_are_kept_as_a_trimmed_storable_label(raw: Any, expected: str):
    label = safe_action(raw, KNOWN)

    assert label == expected
    assert label == label.strip()
    assert label
    assert len(label) <= max(len(action) for action in KNOWN)
    label.encode("utf-8")
