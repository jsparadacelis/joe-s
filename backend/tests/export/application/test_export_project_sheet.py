"""ExportProjectSheet (RGB-44): the project sheet in PDF for a partner or a director."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.export.application.export_project_sheet import ExportProjectSheet
from backend.app.export.domain.ports import SheetPdfRenderer, SheetReader
from backend.app.opportunity.domain.errors import ProjectNotFound, SheetNotFound
from backend.app.opportunity.domain.project_sheet import Completion, ProjectSheet
from backend.app.study.domain.context import RequestContext, Role

STUDY = "11111111-1111-1111-1111-111111111111"
CODE = "PRY-2026-001"
NOW = datetime(2026, 12, 23, 13, 5, tzinfo=timezone.utc)
PDF = b"%PDF-fake"


def a_context(role=Role.DIRECTOR):
    return RequestContext(study_id=STUDY, user_id="demo-user", role=role)


def a_sheet(frozen_version=None):
    return ProjectSheet(CODE, 1, Completion(0, 1, 0), (), frozen_version=frozen_version)


class Harness:
    def __init__(self):
        self.sheets = create_autospec(SheetReader, spec_set=True, instance=True)
        self.sheets.read.return_value = a_sheet()
        self.renderer = create_autospec(SheetPdfRenderer, spec_set=True, instance=True)
        self.renderer.render.return_value = PDF
        self.audit_log = create_autospec(AuditLog, spec_set=True, instance=True)
        self.opened_readers = 0
        self.use_case = ExportProjectSheet(
            self._open_reader, self.renderer, self._open_audit, clock=lambda: NOW
        )

    @contextmanager
    def _open_reader(self):
        self.opened_readers += 1
        yield self.sheets

    @contextmanager
    def _open_audit(self):
        yield self.audit_log

    @property
    def events(self):
        return [call.args[0] for call in self.audit_log.record.call_args_list]


@pytest.fixture
def harness():
    return Harness()


@pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
def test_management_gets_the_pdf_rendered_at_the_export_time_in_madrid(harness, role):
    result = harness.use_case.execute(a_context(role), CODE)

    assert (result.code, result.content) == (CODE, PDF)
    sheet, exported_at = harness.renderer.render.call_args.args
    assert sheet == a_sheet()
    assert exported_at.isoformat() == "2026-12-23T14:05:00+01:00"


@pytest.mark.parametrize(
    ("frozen_version", "label"), [(None, "in_progress"), (1, "frozen")], ids=["live", "frozen"]
)
def test_the_audit_says_which_version_was_exported_and_holds_no_content(
    harness, frozen_version, label
):
    harness.sheets.read.return_value = a_sheet(frozen_version)

    harness.use_case.execute(a_context(), CODE)

    (event,) = harness.events
    assert (event.entity, event.entity_id, event.action) == ("project_sheet", CODE, "export_pdf")
    assert event.outcome is Outcome.OK
    assert event.new_value == {"version": label}


@pytest.mark.parametrize("role", [Role.PROJECT_DIRECTOR, Role.ARCHITECT, Role.ADMINISTRATION])
def test_any_other_role_is_refused_without_reading_and_the_refusal_is_audited(harness, role):
    with pytest.raises(NotPermitted):
        harness.use_case.execute(a_context(role), CODE)

    assert harness.opened_readers == 0
    harness.renderer.render.assert_not_called()
    (event,) = harness.events
    assert (event.entity, event.entity_id, event.action) == ("project_sheet", CODE, "export_pdf")
    assert event.outcome is Outcome.REJECTED


@pytest.mark.parametrize("error", [ProjectNotFound(CODE), SheetNotFound()])
def test_a_project_without_sheet_is_not_audited_as_an_export(harness, error):
    harness.sheets.read.side_effect = error

    with pytest.raises(type(error)):
        harness.use_case.execute(a_context(), CODE)

    assert harness.events == []
    harness.renderer.render.assert_not_called()


def test_if_the_rendering_fails_nothing_is_audited(harness):
    harness.renderer.render.side_effect = RuntimeError("font missing")

    with pytest.raises(RuntimeError):
        harness.use_case.execute(a_context(), CODE)

    assert harness.events == []


def test_the_sheet_is_the_one_the_screen_shows(harness):
    harness.sheets.read.return_value = replace(a_sheet(1), phase=3)

    harness.use_case.execute(a_context(), CODE)

    harness.sheets.read.assert_called_once_with(a_context(), CODE)
