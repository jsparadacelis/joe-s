"""The answer of the model, checked against the packet before anything is saved (RGB-42).

A model may be wrong or may follow an instruction hidden in the data, so its answer is only a
candidate: it becomes a draft when every project, section, figure and date matches the packet.
What is not available is written by the server from the packet, never by the model.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from backend.app.shared.text import is_storable
from backend.app.weekly_report.domain.claims import (
    COMMITMENTS,
    HIGH_RISKS,
    ISSUES,
    PROJECTS,
    WEEKS,
    Evidence,
    unsupported_claim,
)
from backend.app.weekly_report.domain.packet import Packet, ProjectFacts, Section

# One page: about 4,000 characters at most.
MAX_SUMMARY_CHARS = 600
MAX_ITEM_CHARS = 240
MAX_ITEMS = 14
_DETAIL_LIMIT = 300

_SUMMARY = "summary"
_KEYS = frozenset({_SUMMARY, *(section.value for section in Section)})
_ITEM_KEYS = frozenset({"project_code", "text"})


class DraftRejected(Exception):
    """The answer cannot become a draft. `reason` is a code; `detail` stays in the run log."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail[:_DETAIL_LIMIT]
        super().__init__(reason)


@dataclass(frozen=True)
class DraftItem:
    project_code: str
    text: str


@dataclass(frozen=True)
class UnavailableData:
    project_code: str
    fields: tuple[str, ...]

    @property
    def text(self) -> str:
        return f"No disponible: {', '.join(self.fields)}."


@dataclass(frozen=True)
class Draft:
    summary: str
    sections: Mapping[Section, tuple[DraftItem, ...]]
    unavailable: tuple[UnavailableData, ...]
    # Projects the data put in a section and the model did not mention there.
    omitted: tuple[tuple[Section, str], ...]


def check_draft(answer: str, packet: Packet) -> Draft:
    """The draft, or `DraftRejected` with the first thing that does not match the packet."""
    content = _parse(answer)
    sections = {
        section: tuple(_item(raw, section, packet) for raw in content[section.value])
        for section in Section
    }
    for section, items in sections.items():
        if len({item.project_code for item in items}) != len(items):
            raise DraftRejected("duplicated_project", section.value)
    if sum(len(items) for items in sections.values()) > MAX_ITEMS:
        raise DraftRejected("too_long", f"more than {MAX_ITEMS} items")
    summary = _text(content[_SUMMARY], MAX_SUMMARY_CHARS, _SUMMARY)
    _check_claims(summary, _summary_evidence(packet), _SUMMARY)
    return Draft(
        summary=summary,
        sections=sections,
        unavailable=tuple(
            UnavailableData(project.code, project.unavailable())
            for project in packet.projects
            if project.unavailable()
        ),
        omitted=tuple(
            (section, project.code)
            for section in Section
            for project in packet.projects
            if section in project.sections()
            and project.code not in {item.project_code for item in sections[section]}
        ),
    )


def _parse(answer: str) -> dict[str, Any]:
    try:
        content = json.loads(answer)
    except (ValueError, RecursionError):
        raise DraftRejected("invalid_output", "not JSON") from None
    if not isinstance(content, dict) or content.keys() != _KEYS:
        raise DraftRejected("invalid_output", "unexpected keys")
    if not all(isinstance(content[section.value], list) for section in Section):
        raise DraftRejected("invalid_output", "a section is not a list")
    return content


def _item(raw: Any, section: Section, packet: Packet) -> DraftItem:
    if not isinstance(raw, dict) or raw.keys() != _ITEM_KEYS:
        raise DraftRejected("invalid_output", f"{section.value}: unexpected item")
    code = raw["project_code"]
    if not isinstance(code, str):
        raise DraftRejected("invalid_output", f"{section.value}: code is not a text")
    project = packet.find(code)
    if project is None:
        raise DraftRejected("unknown_project", f"{section.value}: {_printable(code)}")
    if section not in project.sections():
        raise DraftRejected("wrong_section", f"{section.value}: {code}")
    text = _text(raw["text"], MAX_ITEM_CHARS, f"{section.value}: {code}")
    _check_claims(text, _project_evidence(project), f"{section.value}: {code}")
    return DraftItem(code, text)


def _text(value: Any, limit: int, where: str) -> str:
    if not isinstance(value, str):
        raise DraftRejected("invalid_output", f"{where}: not a text")
    text = value.strip()
    if not text or len(text) > limit or not is_storable(text):
        raise DraftRejected("invalid_text", f"{where}: empty, too long or not storable")
    return text


def _check_claims(text: str, evidence: Evidence, where: str) -> None:
    claim = unsupported_claim(text, evidence)
    if claim is not None:
        raise DraftRejected("unsupported_claim", f"{where}: {_printable(claim)}")


def _printable(text: str) -> str:
    """Text of the model, safe to store in the run log."""
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def _project_evidence(project: ProjectFacts) -> Evidence:
    amounts = {
        HIGH_RISKS: Decimal(project.open_high_risks),
        ISSUES: Decimal(project.open_issues),
        COMMITMENTS: Decimal(project.missed_commitments),
    }
    if project.delay_weeks is not None:
        amounts[WEEKS] = project.delay_weeks
    promotion = project.promotion
    resumption = project.expected_resumption if project.paused else None
    return Evidence(
        amounts=amounts,
        dates=frozenset(d for d in (resumption, project.next_milestone_on) if d is not None),
        phases=frozenset({project.phase, *((promotion.next_phase,) if promotion else ())}),
        lights=_lights(project),
        paused=project.paused,
        literals=(project.code, *(promotion.missing if promotion else ())),
    )


def _summary_evidence(packet: Packet) -> Evidence:
    return Evidence(
        amounts={PROJECTS: [Decimal(total) for total in packet.totals().values()]},
        dates=frozenset(
            {packet.week_start, packet.week_start + timedelta(days=6), packet.as_of},
        ),
        phases=frozenset(project.phase for project in packet.projects),
        lights=frozenset().union(*(_lights(project) for project in packet.projects)),
        literals=tuple(project.code for project in packet.projects),
    )


def _lights(project: ProjectFacts) -> frozenset[str]:
    return frozenset({project.traffic_light} - {None})
