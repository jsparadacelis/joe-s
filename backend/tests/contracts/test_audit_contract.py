"""Contract of the audit log: `FakeAuditLog` and `PostgresAuditLog`."""

import pytest

from backend.app.audit.domain.event import AuditEvent, Outcome
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER


def event(study_id, action="update"):
    return AuditEvent(
        study_id,
        USER,
        "project_brief",
        "PRY-2026-001",
        action,
        {"a": 1},
        {"a": 2},
        None,
        Outcome.OK,
    )


def test_records_the_events_of_its_study_in_order(backend):
    with backend.unit(STUDY_A) as repos:
        repos.audit.record(event(STUDY_A, "update"))
        repos.audit.record(event(STUDY_A, "promote"))

    assert backend.audit_entities() == [
        (STUDY_A, "project_brief", "update"),
        (STUDY_A, "project_brief", "promote"),
    ]


def test_an_event_of_another_study_is_refused(backend):
    with pytest.raises(backend.refused):
        with backend.unit(STUDY_B) as repos:
            repos.audit.record(event(STUDY_A))

    assert backend.audit_entities() == []


def test_a_failing_unit_of_work_records_nothing(backend):
    with pytest.raises(RuntimeError):
        with backend.unit(STUDY_A) as repos:
            repos.audit.record(event(STUDY_A))
            raise RuntimeError("rollback")

    assert backend.audit_entities() == []
