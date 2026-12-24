"""ExportStudy (RGB-44): authority, one coherent read, and an audit event with counts only."""

from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.domain.event import AuditEvent, Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.export.application.export_study import ExportFormat, ExportStudy
from backend.app.export.domain.ports import StudySnapshotReader
from backend.app.export.domain.snapshot import EntityRows, StudySnapshot
from backend.app.study.domain.context import RequestContext, Role

STUDY = "11111111-1111-1111-1111-111111111111"
NOW = datetime(2026, 12, 23, 13, 5, tzinfo=timezone.utc)
SECRET_VALUE = "Cliente Confidencial (sample)"


def a_context(role=Role.PARTNER):
    return RequestContext(study_id=STUDY, user_id="demo-user", role=role)


@pytest.fixture
def snapshot():
    return StudySnapshot(
        STUDY,
        (
            EntityRows("studies", ("id", "name"), ((STUDY, "A (sample)"),)),
            EntityRows("opportunities", ("client",), ((SECRET_VALUE,), ("Otro",))),
            EntityRows("risks", ("id",), ()),
        ),
    )


class Harness:
    def __init__(self, snapshot):
        self.reader = create_autospec(StudySnapshotReader, spec_set=True, instance=True)
        self.reader.read.return_value = snapshot
        self.audit_log = create_autospec(AuditLog, spec_set=True, instance=True)
        self.calls: list[str] = []
        self.reader.read.side_effect = lambda: self.calls.append("read") or snapshot
        self.audit_log.record.side_effect = lambda event: self.calls.append(
            f"audit:{event.outcome.value}"
        )
        self.opened_readers = 0
        self.opened_audits = 0
        self.use_case = ExportStudy(self._open_reader, self._open_audit, clock=lambda: NOW)

    @contextmanager
    def _open_reader(self):
        self.opened_readers += 1
        yield self.reader

    @contextmanager
    def _open_audit(self):
        self.opened_audits += 1
        yield self.audit_log

    @property
    def events(self) -> list[AuditEvent]:
        return [call.args[0] for call in self.audit_log.record.call_args_list]


@pytest.fixture
def harness(snapshot):
    return Harness(snapshot)


@pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_management_gets_the_snapshot_and_the_export_time_in_madrid(
    harness, snapshot, role, export_format
):
    result = harness.use_case.execute(a_context(role), export_format)

    assert result.snapshot is snapshot
    assert result.exported_at.isoformat() == "2026-12-23T14:05:00+01:00"


@pytest.mark.parametrize("export_format", list(ExportFormat))
def test_a_successful_export_is_audited_with_counts_and_never_with_content(harness, export_format):
    harness.use_case.execute(a_context(), export_format)

    (event,) = harness.events
    assert (event.entity, event.entity_id, event.user_id, event.study_id) == (
        "study_export",
        STUDY,
        "demo-user",
        STUDY,
    )
    assert event.action == f"export_{export_format.value}"
    assert event.outcome is Outcome.OK
    assert event.new_value == {"counts": {"studies": 1, "opportunities": 2, "risks": 0}}
    assert SECRET_VALUE not in repr(event)


def test_the_audit_is_written_after_the_read_and_in_its_own_unit(harness):
    harness.use_case.execute(a_context(), ExportFormat.JSON)

    assert harness.calls == ["read", "audit:ok"]
    assert (harness.opened_readers, harness.opened_audits) == (1, 1)


@pytest.mark.parametrize(
    "role",
    [
        Role.PROJECT_DIRECTOR,
        Role.TECHNICAL_LEAD,
        Role.ARCHITECT,
        Role.SITE_COLLABORATOR,
        Role.ADMINISTRATION,
    ],
)
def test_any_other_role_is_refused_before_reading_anything_and_the_refusal_is_audited(
    harness, role
):
    with pytest.raises(NotPermitted) as raised:
        harness.use_case.execute(a_context(role), ExportFormat.ZIP)

    assert raised.value.code == "no_authority"
    harness.reader.read.assert_not_called()
    assert harness.opened_readers == 0
    (event,) = harness.events
    assert (event.entity, event.entity_id, event.action) == ("study_export", STUDY, "export_zip")
    assert event.outcome is Outcome.REJECTED
    assert event.new_value == {"error": "no_authority"}


def test_if_the_audit_cannot_be_written_nothing_is_delivered(harness):
    harness.audit_log.record.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError):
        harness.use_case.execute(a_context(), ExportFormat.JSON)


def test_if_the_read_fails_no_success_is_audited(harness):
    harness.reader.read.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError):
        harness.use_case.execute(a_context(), ExportFormat.JSON)

    assert harness.events == []


def test_the_default_clock_gives_an_aware_instant(snapshot):
    harness = Harness(snapshot)
    use_case = ExportStudy(harness._open_reader, harness._open_audit)

    result = use_case.execute(a_context(), ExportFormat.JSON)

    assert result.exported_at.utcoffset() is not None
