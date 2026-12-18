"""The states of a change request, the transitions between them and how the promoter's
decision was received (RGB-38)."""

from __future__ import annotations

from enum import Enum


class ChangeStatus(str, Enum):
    PROPOSED = "proposed"
    ANALYZED = "analyzed"
    APPROVED = "approved"
    REJECTED = "rejected"
    IMPLEMENTED = "implemented"


class Transition(str, Enum):
    ANALYZE = "analyze"
    APPROVE = "approve"
    REJECT = "reject"
    IMPLEMENT = "implement"


class DecisionMedium(str, Enum):
    EMAIL = "email"
    MEETING = "meeting"
    SIGNATURE = "signature"
    OTHER = "other"
