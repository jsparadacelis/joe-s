"""Decision use cases (RGB-39) with simulated ports: immutable records, supersession, audit.

Names fixed here (`backend.app.risks.application.*`):
- `view`: `DecisionView(decision, can_supersede)` and
  `DecisionResult(decision: DecisionView | None, error)`.
- `record_decision.RecordDecision(repo, roles, audit_log, today).execute(context, code, data)
  -> DecisionResult`, `today` a callable returning a `date`; `data = {summary, decided_by,
  decided_on, supersedes?}`.
- `list_decisions.ListDecisions(repo, roles).read(context, code) -> list[DecisionView]`
Port in `backend.app.risks.domain.ports`: `DecisionRepository`.
"""

from dataclasses import replace
from datetime import date, datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.list_decisions import ListDecisions
from backend.app.risks.application.record_decision import RecordDecision
from backend.app.risks.application.view import DecisionView
from backend.app.risks.domain.errors import (
    DecisionAlreadySuperseded,
    DecisionNotFound,
    Forbidden,
    InvalidField,
    ProjectNotFound,
)
from backend.app.risks.domain.ports import DecisionRepository
from backend.tests.risks.application.support import (
    CODE,
    DECIDED_BY,
    DECISION_DATA,
    EDITOR,
    PROJECT,
    SUMMARY,
    TODAY,
    a_context,
    a_decision,
    events,
    rejected,
)


@pytest.fixture
def repo():
    repository = create_autospec(DecisionRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    repository.add.side_effect = lambda project_id, decision: replace(decision, id="decision-2")
    return repository


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = EDITOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def record(repo, roles, audit_log):
    return RecordDecision(repo, roles, audit_log, lambda: TODAY)


class TestRecord:
    def test_an_editor_records_a_decision_and_it_is_audited(self, record, repo, audit_log):
        result = record.execute(a_context(), CODE, DECISION_DATA)

        assert result.error is None
        saved = result.decision.decision
        assert (saved.id, saved.summary, saved.decided_by, saved.decided_on) == (
            "decision-2",
            SUMMARY,
            DECIDED_BY,
            date(2026, 12, 10),
        )
        assert (saved.recorded_by, saved.supersedes) == ("demo-user", None)
        assert result.decision.can_supersede is True
        repo.add.assert_called_once()
        repo.get.assert_not_called()
        (event,) = events(audit_log)
        assert (
            event.entity,
            event.entity_id,
            event.action,
            event.version,
            event.outcome,
        ) == ("decision", "decision-2", "create", 1, Outcome.OK)
        assert event.new_value == {
            "summary": SUMMARY,
            "decided_by": DECIDED_BY,
            "decided_on": "2026-12-10",
            "supersedes": None,
        }

    def test_a_new_decision_supersedes_an_earlier_one(self, record, repo, audit_log):
        repo.get.return_value = a_decision()

        result = record.execute(a_context(), CODE, {**DECISION_DATA, "supersedes": "decision-1"})

        assert result.error is None
        assert result.decision.decision.supersedes == "decision-1"
        repo.get.assert_called_once_with("project-1", "decision-1", lock=True)
        (event,) = events(audit_log)
        assert (event.entity_id, event.action) == ("decision-2", "supersede")
        assert event.old_value == {"decision_id": "decision-1"}
        assert event.new_value["supersedes"] == "decision-1"

    def test_a_decision_is_superseded_only_once(self, record, repo, audit_log):
        repo.get.return_value = a_decision(superseded_by="decision-3")

        result = record.execute(a_context(), CODE, {**DECISION_DATA, "supersedes": "decision-1"})

        assert isinstance(result.error, DecisionAlreadySuperseded)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.new_value) == (
            CODE,
            "supersede",
            {"error": "decision_already_superseded"},
        )

    def test_superseding_an_unknown_decision_is_raised(self, record, repo):
        repo.get.return_value = None

        with pytest.raises(DecisionNotFound):
            record.execute(a_context(), CODE, {**DECISION_DATA, "supersedes": "decision-9"})

        repo.add.assert_not_called()

    def test_without_edition_it_is_forbidden_and_audited(self, record, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = record.execute(a_context(), CODE, DECISION_DATA)

        assert isinstance(result.error, Forbidden)
        assert result.decision is None
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity, event.entity_id, event.action, event.new_value) == (
            "decision",
            CODE,
            "create",
            {"error": "forbidden"},
        )

    @pytest.mark.parametrize(
        "data",
        [
            None,
            {**DECISION_DATA, "summary": " "},
            {**DECISION_DATA, "decided_by": ""},
            {**DECISION_DATA, "decided_on": "2026-12-17"},
            {**DECISION_DATA, "supersedes": 7},
        ],
    )
    def test_invalid_input_is_returned_and_audited(self, record, repo, audit_log, data):
        result = record.execute(a_context(), CODE, data)

        assert isinstance(result.error, InvalidField)
        repo.add.assert_not_called()
        assert len(rejected(audit_log)) == 1

    def test_an_unknown_project_is_raised(self, record, repo):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            record.execute(a_context(), CODE, DECISION_DATA)

    def test_the_default_today_is_the_madrid_calendar_day(
        self, monkeypatch, repo, roles, audit_log
    ):
        class FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                instant = datetime(2026, 3, 29, 23, 30, tzinfo=timezone.utc)
                return instant if tz is None else instant.astimezone(tz)

        monkeypatch.setattr("backend.app.shared.clock.datetime", FrozenDatetime)
        monkeypatch.setattr(
            "backend.app.risks.application.record_decision.datetime",
            FrozenDatetime,
            raising=False,
        )
        record = RecordDecision(repo, roles, audit_log)

        result = record.execute(a_context(), CODE, {**DECISION_DATA, "decided_on": "2026-03-30"})

        assert result.error is None
        assert result.decision.decision.decided_on == date(2026, 3, 30)


class TestList:
    def test_lists_the_decisions_and_who_may_supersede_each(self, repo, roles):
        repo.list.return_value = [
            a_decision(id="decision-1", superseded_by="decision-2"),
            a_decision(id="decision-2", supersedes="decision-1"),
        ]

        views = ListDecisions(repo, roles).read(a_context(), CODE)

        assert all(isinstance(view, DecisionView) for view in views)
        assert [(view.decision.id, view.can_supersede) for view in views] == [
            ("decision-1", False),
            ("decision-2", True),
        ]
        repo.list.assert_called_once_with("project-1")

    def test_any_member_reads_without_superseding(self, repo, roles):
        repo.list.return_value = [a_decision()]
        roles.roles_of.return_value = frozenset()

        (view,) = ListDecisions(repo, roles).read(a_context(), CODE)

        assert view.can_supersede is False

    def test_an_unknown_project_is_raised(self, repo, roles):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ListDecisions(repo, roles).read(a_context(), CODE)
