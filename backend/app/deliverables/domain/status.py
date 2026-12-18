"""The documentary states of an exit document and the transitions between them (RGB-36)."""

from __future__ import annotations

from enum import Enum


class DocumentStatus(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    ISSUED = "issued"
    CORRECTED = "corrected"
    FINAL = "final"
    ARCHIVED = "archived"


class Transition(str, Enum):
    SUBMIT = "submit"
    RETURN_TO_DRAFT = "return_to_draft"
    APPROVE = "approve"
    ISSUE = "issue"
    CORRECT = "correct"
    FINALIZE = "finalize"
    ARCHIVE = "archive"
