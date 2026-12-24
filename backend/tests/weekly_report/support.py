"""Builders shared by the weekly report tests (RGB-42). Everything is fictitious."""

import json
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

from backend.app.study.domain.context import RequestContext, Role
from backend.app.weekly_report.domain.packet import Packet, ProjectFacts, Promotion
from backend.app.weekly_report.domain.ports import WriterReply

WEEK = date(2026, 12, 21)  # Monday
TODAY = date(2026, 12, 23)  # Wednesday
NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
CODE = "PRY-2026-001"
OTHER = "PRY-2026-002"


def a_context(role=Role.PARTNER, study_id="demo-study"):
    return RequestContext(study_id=study_id, user_id="demo-user", role=role)


def facts(code=CODE, **changes):
    """A project with every datum, nothing exceptional in it."""
    base = ProjectFacts(
        code=code,
        phase=4,
        phase_name="Proyecto básico",
        traffic_light="green",
        delay_weeks=Decimal("0.0"),
        paused=False,
        expected_resumption=None,
        promotion=Promotion("in_progress", 5, ("aprobación del entregable",)),
        open_high_risks=0,
        open_issues=0,
        next_milestone_on=date(2027, 1, 15),
        missed_commitments=0,
    )
    return replace(base, **changes)


def late(code=CODE, **changes):
    return facts(code, **{"traffic_light": "red", "delay_weeks": Decimal("1.5"), **changes})


def packet(*projects):
    return Packet(week_start=WEEK, as_of=TODAY, projects=projects or (late(),))


def item(text, code=CODE):
    return {"project_code": code, "text": text}


def answer(summary="Hay 1 proyecto en riesgo.", **sections):
    empty = {"at_risk": [], "upcoming_promotions": [], "blockers": [], "pauses": []}
    return {"summary": summary, **empty, **sections}


GOOD_ANSWER = answer(at_risk=[item("Semáforo en rojo, con 1,5 semanas de retraso.")])


def reply(content=None, **changes):
    text = json.dumps(GOOD_ANSWER if content is None else content, ensure_ascii=False)
    base = WriterReply(text=text, model="claude-opus-5-6", input_tokens=900, output_tokens=300)
    return replace(base, **changes)
