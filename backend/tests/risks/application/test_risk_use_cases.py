"""Risk and issue use cases (RGB-39) with simulated ports: permissions, auditing and links.

Names fixed here (`backend.app.risks.application.*`):
- `view`: `RiskView(risk, permissions)` and `RiskResult(risk: RiskView | None, error)`.
- `create_risk.CreateRisk(repo, roles, audit_log).execute(context, code, data) -> RiskResult`
- `propose_risk_from_alert.ProposeRiskFromAlert(repo, alerts, roles, audit_log)
  .execute(context, code, data) -> RiskResult` with `data = {"alert_code": ...}`.
- `edit_risk.EditRisk(repo, roles, audit_log).execute(context, code, risk_id, fields)
  -> RiskResult`
- `transition_risk.TransitionRisk(repo, roles, audit_log).execute(context, code, risk_id,
  action, reason=None) -> RiskResult`
- `list_risks.ListRisks(repo, roles).read(context, code) -> list[RiskView]`
Ports in `backend.app.risks.domain.ports`: `RiskRepository`, `ActiveAlerts`, `RiskProject`.
Business rejections are returned and audited; unknown project or risk are raised.
"""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.create_risk import CreateRisk
from backend.app.risks.application.edit_risk import EditRisk
from backend.app.risks.application.list_risks import ListRisks
from backend.app.risks.application.propose_risk_from_alert import ProposeRiskFromAlert
from backend.app.risks.application.transition_risk import TransitionRisk
from backend.app.risks.application.view import RiskView
from backend.app.risks.domain.errors import (
    AlertAlreadyProposed,
    Forbidden,
    InvalidField,
    InvalidTransition,
    ProjectNotFound,
    RiskLocked,
    RiskNotFound,
    UnknownAlert,
)
from backend.app.risks.domain.ports import ActiveAlerts, RiskRepository
from backend.app.risks.domain.risk import Impact, RiskKind, RiskStatus
from backend.tests.risks.application.support import (
    ALERT,
    CODE,
    DESCRIPTION,
    EDITOR,
    OWNER,
    PROJECT,
    RESPONSE,
    RISK_DATA,
    a_context,
    a_risk,
    events,
    rejected,
)

NON_EDITORS = [frozenset(), frozenset({ProjectRole.LICENSED_SIGNATORY})]


@pytest.fixture
def repo():
    repository = create_autospec(RiskRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    repository.is_member.return_value = True
    repository.has_pending_alert.return_value = False
    repository.add.side_effect = lambda project_id, risk: replace(risk, id="risk-1")
    return repository


@pytest.fixture
def alerts():
    source = create_autospec(ActiveAlerts, spec_set=True, instance=True)
    source.alerts_of.return_value = [ALERT]
    return source


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = EDITOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


class TestCreate:
    def test_an_editor_creates_an_open_risk_and_it_is_audited(self, repo, roles, audit_log):
        result = CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, RISK_DATA)

        assert result.error is None
        saved = result.risk.risk
        assert (saved.id, saved.kind, saved.status, saved.version) == (
            "risk-1",
            RiskKind.RISK,
            RiskStatus.OPEN,
            1,
        )
        repo.add.assert_called_once()
        assert repo.add.call_args.args[0] == "project-1"
        repo.is_member.assert_called_once_with(OWNER)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version, event.outcome) == (
            "risk",
            "risk-1",
            "create",
            1,
            Outcome.OK,
        )
        assert event.new_value == {
            "kind": "risk",
            "status": "open",
            "description": DESCRIPTION,
            "impact": "high",
            "owner_id": OWNER,
            "response": RESPONSE,
            "review_on": "2027-01-15",
            "origin_alert": None,
        }

    def test_an_issue_is_created_the_same_way(self, repo, roles, audit_log):
        result = CreateRisk(repo, roles, audit_log).execute(
            a_context(), CODE, {**RISK_DATA, "kind": "issue"}
        )

        assert result.risk.risk.kind is RiskKind.ISSUE

    def test_the_view_carries_the_permissions_of_the_editor(self, repo, roles, audit_log):
        result = CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, RISK_DATA)

        assert isinstance(result.risk, RiskView)
        assert (result.risk.permissions.can_edit, result.risk.permissions.actions) == (
            True,
            ("close", "occur"),
        )

    def test_an_unknown_project_is_raised(self, repo, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, RISK_DATA)

        repo.add.assert_not_called()

    @pytest.mark.parametrize("project_roles", NON_EDITORS)
    def test_without_edition_it_is_forbidden_and_audited(
        self, repo, roles, audit_log, project_roles
    ):
        roles.roles_of.return_value = project_roles

        result = CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, RISK_DATA)

        assert isinstance(result.error, Forbidden)
        assert result.risk is None
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity, event.entity_id, event.action, event.new_value) == (
            "risk",
            CODE,
            "create",
            {"error": "forbidden"},
        )

    def test_the_owner_must_be_a_member_of_the_study(self, repo, roles, audit_log):
        repo.is_member.return_value = False

        result = CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, RISK_DATA)

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "owner_id"
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.new_value == {"error": "invalid_field"}

    @pytest.mark.parametrize(
        "data",
        [None, [], {**RISK_DATA, "description": " "}, {**RISK_DATA, "impact": "huge"}],
    )
    def test_invalid_input_is_returned_and_audited(self, repo, roles, audit_log, data):
        result = CreateRisk(repo, roles, audit_log).execute(a_context(), CODE, data)

        assert isinstance(result.error, InvalidField)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.action == "create"


class TestProposeFromAlert:
    def test_an_active_alert_becomes_a_proposed_risk(self, repo, alerts, roles, audit_log):
        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, {"alert_code": "pre_1980_building"}
        )

        assert result.error is None
        proposed = result.risk.risk
        assert (proposed.status, proposed.origin_alert, proposed.owner_id) == (
            RiskStatus.PROPOSED,
            "pre_1980_building",
            None,
        )
        assert (proposed.description, proposed.impact) == (ALERT.message, Impact.MEDIUM)
        alerts.alerts_of.assert_called_once_with("project-1")
        repo.has_pending_alert.assert_called_once_with("project-1", "pre_1980_building")
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "risk",
            "risk-1",
            "propose",
            1,
        )
        assert event.new_value["status"] == "proposed"
        assert event.new_value["origin_alert"] == "pre_1980_building"

    def test_the_proposal_offers_accept_and_dismiss(self, repo, alerts, roles, audit_log):
        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, {"alert_code": "pre_1980_building"}
        )

        assert result.risk.permissions.actions == ("accept", "dismiss")

    def test_an_alert_that_is_not_active_is_refused_and_audited(
        self, repo, alerts, roles, audit_log
    ):
        alerts.alerts_of.return_value = []

        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, {"alert_code": "pre_1980_building"}
        )

        assert isinstance(result.error, UnknownAlert)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.new_value) == (
            CODE,
            "propose",
            {"error": "unknown_alert"},
        )

    def test_an_alert_already_proposed_or_open_is_refused(self, repo, alerts, roles, audit_log):
        repo.has_pending_alert.return_value = True

        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, {"alert_code": "pre_1980_building"}
        )

        assert isinstance(result.error, AlertAlreadyProposed)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.new_value == {"error": "alert_already_proposed"}

    @pytest.mark.parametrize("data", [None, {}, {"alert_code": ""}, {"alert_code": 3}])
    def test_a_missing_alert_code_is_invalid(self, repo, alerts, roles, audit_log, data):
        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, data
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "alert_code"
        repo.add.assert_not_called()
        assert len(rejected(audit_log)) == 1

    @pytest.mark.parametrize("project_roles", NON_EDITORS)
    def test_without_edition_it_is_forbidden_and_audited(
        self, repo, alerts, roles, audit_log, project_roles
    ):
        roles.roles_of.return_value = project_roles

        result = ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
            a_context(), CODE, {"alert_code": "pre_1980_building"}
        )

        assert isinstance(result.error, Forbidden)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("propose", {"error": "forbidden"})

    def test_an_unknown_project_is_raised(self, repo, alerts, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ProposeRiskFromAlert(repo, alerts, roles, audit_log).execute(
                a_context(), CODE, {"alert_code": "pre_1980_building"}
            )


class TestEdit:
    def test_an_editor_changes_fields_and_it_is_audited(self, repo, roles, audit_log):
        repo.get.return_value = a_risk()

        result = EditRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", {"description": "Otra (sample)", "review_on": None}
        )

        assert result.error is None
        edited = result.risk.risk
        assert (edited.description, edited.review_on, edited.version) == (
            "Otra (sample)",
            None,
            2,
        )
        repo.get.assert_called_once_with("project-1", "risk-1", lock=True)
        repo.save.assert_called_once_with(edited)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "risk",
            "risk-1",
            "update",
            2,
        )
        assert event.old_value == {"description": DESCRIPTION, "review_on": "2027-01-15"}
        assert event.new_value == {"description": "Otra (sample)", "review_on": None}

    def test_a_new_owner_must_be_a_member(self, repo, roles, audit_log):
        repo.get.return_value = a_risk()
        repo.is_member.return_value = False

        result = EditRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", {"owner_id": "member-9"}
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "owner_id"
        repo.is_member.assert_called_once_with("member-9")
        repo.save.assert_not_called()
        assert len(rejected(audit_log)) == 1

    def test_an_unknown_risk_is_raised(self, repo, roles, audit_log):
        repo.get.return_value = None

        with pytest.raises(RiskNotFound):
            EditRisk(repo, roles, audit_log).execute(
                a_context(), CODE, "risk-9", {"description": "x"}
            )

    def test_without_edition_it_is_forbidden_and_audited(self, repo, roles, audit_log):
        repo.get.return_value = a_risk()
        roles.roles_of.return_value = frozenset()

        result = EditRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", {"description": "x"}
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.version, event.new_value) == (
            "risk-1",
            "update",
            1,
            {"error": "forbidden"},
        )

    @pytest.mark.parametrize("status", [RiskStatus.CLOSED, RiskStatus.DISMISSED])
    def test_a_closed_item_is_locked_and_audited(self, repo, roles, audit_log, status):
        repo.get.return_value = a_risk(status)

        result = EditRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", {"description": "x"}
        )

        assert isinstance(result.error, RiskLocked)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.new_value == {"error": "risk_locked"}


class TestTransition:
    def test_accept_opens_a_proposed_risk(self, repo, roles, audit_log):
        repo.get.return_value = a_risk(RiskStatus.PROPOSED, origin_alert="pre_1980_building")

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "accept"
        )

        assert result.error is None
        assert result.risk.risk.status is RiskStatus.OPEN
        repo.save.assert_called_once_with(result.risk.risk)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "risk",
            "risk-1",
            "accept",
            2,
        )
        assert event.old_value == {"status": "proposed", "version": 1}
        assert event.new_value == {"status": "open", "version": 2}

    def test_accept_without_owner_is_refused_and_audited(self, repo, roles, audit_log):
        repo.get.return_value = a_risk(RiskStatus.PROPOSED, owner_id=None)

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "accept"
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "owner_id"
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("accept", {"error": "invalid_field"})

    def test_dismiss_records_the_reason(self, repo, roles, audit_log):
        repo.get.return_value = a_risk(RiskStatus.PROPOSED, owner_id=None)

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "dismiss", "No aplica a esta parcela (sample)"
        )

        assert result.error is None
        dismissed = result.risk.risk
        assert (dismissed.status, dismissed.dismissal_reason) == (
            RiskStatus.DISMISSED,
            "No aplica a esta parcela (sample)",
        )
        (event,) = events(audit_log)
        assert event.action == "dismiss"
        assert event.new_value == {
            "status": "dismissed",
            "version": 2,
            "reason": "No aplica a esta parcela (sample)",
        }

    @pytest.mark.parametrize("reason", [None, "", "   "])
    def test_dismiss_without_reason_is_refused_and_audited(self, repo, roles, audit_log, reason):
        repo.get.return_value = a_risk(RiskStatus.PROPOSED)

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "dismiss", reason
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "reason"
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("dismiss", {"error": "invalid_field"})

    def test_close_closes_an_open_issue(self, repo, roles, audit_log):
        repo.get.return_value = a_risk(RiskStatus.OPEN, RiskKind.ISSUE)

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "close"
        )

        assert result.risk.risk.status is RiskStatus.CLOSED
        (event,) = events(audit_log)
        assert (event.action, event.new_value) == ("close", {"status": "closed", "version": 2})

    def test_occur_creates_a_linked_issue_and_closes_the_risk(self, repo, roles, audit_log):
        repo.get.return_value = a_risk()
        repo.add.side_effect = lambda project_id, risk: replace(risk, id="issue-1")

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", "occur"
        )

        assert result.error is None
        closed = result.risk.risk
        assert (closed.id, closed.status, closed.issue_id, closed.version) == (
            "risk-1",
            RiskStatus.CLOSED,
            "issue-1",
            2,
        )
        project_id, issue = repo.add.call_args.args
        assert project_id == "project-1"
        assert (issue.kind, issue.status, issue.from_risk_id) == (
            RiskKind.ISSUE,
            RiskStatus.OPEN,
            "risk-1",
        )
        repo.save.assert_called_once_with(closed)
        occurred, created = events(audit_log)
        assert (occurred.entity_id, occurred.action, occurred.version) == ("risk-1", "occur", 2)
        assert occurred.new_value == {"status": "closed", "version": 2, "issue_id": "issue-1"}
        assert (created.entity, created.entity_id, created.action, created.version) == (
            "risk",
            "issue-1",
            "create",
            1,
        )
        assert created.new_value["kind"] == "issue"
        assert created.new_value["from_risk_id"] == "risk-1"

    @pytest.mark.parametrize(
        ("status", "kind", "action"),
        [
            (RiskStatus.OPEN, RiskKind.RISK, "accept"),
            (RiskStatus.CLOSED, RiskKind.RISK, "close"),
            (RiskStatus.OPEN, RiskKind.ISSUE, "occur"),
            (RiskStatus.DISMISSED, RiskKind.RISK, "accept"),
            (RiskStatus.OPEN, RiskKind.RISK, "approve"),
            (RiskStatus.OPEN, RiskKind.RISK, None),
        ],
    )
    def test_an_invalid_transition_is_refused_and_audited(
        self, repo, roles, audit_log, status, kind, action
    ):
        repo.get.return_value = a_risk(status, kind)

        result = TransitionRisk(repo, roles, audit_log).execute(a_context(), CODE, "risk-1", action)

        assert isinstance(result.error, InvalidTransition)
        repo.save.assert_not_called()
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.version, event.new_value) == (
            "risk-1",
            str(action),
            1,
            {"error": "invalid_transition"},
        )

    @pytest.mark.parametrize("action", ["accept", "dismiss"])
    def test_without_edition_nobody_accepts_nor_dismisses(self, repo, roles, audit_log, action):
        repo.get.return_value = a_risk(RiskStatus.PROPOSED)
        roles.roles_of.return_value = frozenset()

        result = TransitionRisk(repo, roles, audit_log).execute(
            a_context(), CODE, "risk-1", action, "Motivo (sample)"
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == (action, {"error": "forbidden"})

    def test_an_unknown_risk_is_raised(self, repo, roles, audit_log):
        repo.get.return_value = None

        with pytest.raises(RiskNotFound):
            TransitionRisk(repo, roles, audit_log).execute(a_context(), CODE, "risk-9", "close")


class TestList:
    def test_lists_each_item_with_the_permissions_of_the_asker(self, repo, roles):
        repo.list.return_value = [
            a_risk(RiskStatus.PROPOSED, id="risk-1"),
            a_risk(RiskStatus.CLOSED, id="risk-2", issue_id="issue-1"),
            a_risk(RiskStatus.OPEN, RiskKind.ISSUE, id="issue-1", from_risk_id="risk-2"),
        ]

        views = ListRisks(repo, roles).read(a_context(), CODE)

        assert [view.risk.id for view in views] == ["risk-1", "risk-2", "issue-1"]
        assert all(isinstance(view, RiskView) for view in views)
        assert [view.permissions.actions for view in views] == [
            ("accept", "dismiss"),
            (),
            ("close",),
        ]
        repo.list.assert_called_once_with("project-1")

    def test_any_member_reads_without_actions(self, repo, roles):
        repo.list.return_value = [a_risk(RiskStatus.PROPOSED)]
        roles.roles_of.return_value = frozenset()

        (view,) = ListRisks(repo, roles).read(a_context(), CODE)

        assert (view.permissions.can_edit, view.permissions.actions) == (False, ())

    def test_an_unknown_project_is_raised(self, repo, roles):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ListRisks(repo, roles).read(a_context(), CODE)
