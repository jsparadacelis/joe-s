"""The writer used while the platform has no API key: the application works and says so."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.weekly_report.domain.ports import WriterFailure, WriterReply


class UnconfiguredDraftWriter:
    def __init__(self, model: str) -> None:
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def write(self, instructions: str, payload: Mapping[str, Any]) -> WriterReply:
        raise WriterFailure("not_configured", "ANTHROPIC_API_KEY is not set")
