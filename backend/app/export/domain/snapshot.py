"""The rows of a study read at one instant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EntityRows:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]

    def records(self) -> list[dict[str, Any]]:
        return [dict(zip(self.columns, row, strict=True)) for row in self.rows]


@dataclass(frozen=True)
class StudySnapshot:
    study_id: str
    entities: tuple[EntityRows, ...]

    def counts(self) -> dict[str, int]:
        return {entity.name: len(entity.rows) for entity in self.entities}
