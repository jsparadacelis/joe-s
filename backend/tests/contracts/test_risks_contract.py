"""Contract of the risks repositories (RGB-39): `fake_risks` against `PostgresRisks`,
`PostgresDecisions` and `TechnicalDataAlerts`."""

from dataclasses import replace
from datetime import date

import pytest

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.risk import Impact, Risk, RiskStatus
from backend.app.technical_data.domain.catalog import Source
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"
UNKNOWN = "00000000-0000-0000-0000-000000000000"
TODAY = date(2026, 12, 19)
OLD_BUILDING = TechnicalDatum("year", "1960", Source.MANUAL, None, False)


def a_risk(project, owner, kind="risk"):
    return Risk.create(
        project_id=project,
        kind=kind,
        description="Retraso en la licencia (sample)",
        impact="high",
        owner_id=owner,
        response="Pedir cita (sample)",
        review_on="2027-01-15",
    )


def a_decision(project, summary="Fachada ventilada (sample)", on="2026-12-01", replaces=None):
    return DecisionRecord.record(
        project_id=project,
        summary=summary,
        decided_by="Cliente (sample)",
        decided_on=on,
        recorded_by=USER,
        today=TODAY,
        replaces=replaces,
    )


class TestRisks:
    def test_adds_lists_and_links_the_issue_to_its_risk(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        owner = backend.add_member(STUDY_A)
        with backend.unit(STUDY_A) as repos:
            assert repos.risks.get_project(CODE).id == project
            assert repos.risks.list(project) == []
            risk = repos.risks.add(project, a_risk(project, owner))

        closed, issue = risk.occur()
        with backend.unit(STUDY_A) as repos:
            repos.risks.save(closed)
            issue = repos.risks.add(project, issue)
        with backend.unit(STUDY_A) as repos:
            listed = repos.risks.list(project)
            read = repos.risks.get(project, risk.id)

        assert risk.id and (risk.project_id, risk.version, risk.owner_id) == (project, 1, owner)
        assert [(r.id, r.status, r.issue_id) for r in listed] == [
            (risk.id, RiskStatus.CLOSED, issue.id),
            (issue.id, RiskStatus.OPEN, None),
        ]
        assert listed[1].from_risk_id == risk.id
        assert read == listed[0]

    def test_saves_the_editable_fields(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        owner = backend.add_member(STUDY_A)
        with backend.unit(STUDY_A) as repos:
            risk = repos.risks.add(project, a_risk(project, owner))

        edited = replace(
            risk.edit({"impact": "low", "description": "Otra (sample)"}),
            status=RiskStatus.CLOSED,
        )
        with backend.unit(STUDY_A) as repos:
            repos.risks.save(edited)
        with backend.unit(STUDY_A) as repos:
            read = repos.risks.get(project, risk.id)

        assert (read.impact, read.description, read.status, read.version) == (
            Impact.LOW,
            "Otra (sample)",
            RiskStatus.CLOSED,
            edited.version,
        )

    def test_unknown_or_malformed_ids_find_nothing(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            assert repos.risks.get(project, UNKNOWN) is None
            assert repos.risks.get(project, "risk-1") is None
            assert repos.risks.is_member("member-1") is False
            assert repos.risks.is_member(UNKNOWN) is False

    @pytest.mark.parametrize(("status", "member"), [("active", True), ("invited", True)])
    def test_a_member_of_the_study_that_is_not_revoked(self, backend, status, member):
        member_id = backend.add_member(STUDY_A, status)
        revoked = backend.add_member(STUDY_A, "revoked")
        foreign = backend.add_member(STUDY_B)

        with backend.unit(STUDY_A) as repos:
            assert repos.risks.is_member(member_id) is member
            assert repos.risks.is_member(revoked) is False
            assert repos.risks.is_member(foreign) is False

    def test_a_pending_alert_is_a_proposed_or_open_risk_from_it(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        owner = backend.add_member(STUDY_A)
        with backend.unit(STUDY_A) as repos:
            repos.technical_data.save(project, [OLD_BUILDING])
        with backend.unit(STUDY_A) as repos:
            (alert,) = repos.alerts.alerts_of(project)
            assert repos.risks.has_pending_alert(project, alert.code) is False
            proposed = repos.risks.add(project, Risk.propose_from_alert(project, alert))
        with backend.unit(STUDY_A) as repos:
            assert repos.risks.has_pending_alert(project, alert.code) is True
            accepted = proposed.edit({"owner_id": owner}).accept()
            repos.risks.save(accepted)
        with backend.unit(STUDY_A) as repos:
            assert repos.risks.has_pending_alert(project, alert.code) is True
            repos.risks.save(accepted.close())
        with backend.unit(STUDY_A) as repos:
            assert repos.risks.has_pending_alert(project, alert.code) is False

    def test_another_study_neither_reads_nor_writes_the_risks(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        owner = backend.add_member(STUDY_A)
        with backend.unit(STUDY_A) as repos:
            risk = repos.risks.add(project, a_risk(project, owner))

        with backend.unit(STUDY_B) as repos:
            assert repos.risks.get_project(CODE) is None
            assert repos.risks.list(project) == []
            assert repos.risks.get(project, risk.id) is None
            assert repos.risks.is_member(owner) is False
            repos.risks.save(risk.edit({"impact": "low"}))
        with pytest.raises(ProjectNotFound):
            with backend.unit(STUDY_B) as repos:
                repos.risks.add(project, a_risk(project, owner))

        with backend.unit(STUDY_A) as repos:
            assert [r.impact for r in repos.risks.list(project)] == [Impact.HIGH]


class TestDecisions:
    def test_lists_by_decision_date_and_links_the_successor(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            assert repos.decisions.get_project(CODE).id == project
            later = repos.decisions.add(
                project, a_decision(project, "Later (sample)", "2026-12-10")
            )
        with backend.unit(STUDY_A) as repos:
            first = repos.decisions.add(project, a_decision(project, "First (sample)"))
        with backend.unit(STUDY_A) as repos:
            successor = repos.decisions.add(
                project, a_decision(project, "Successor (sample)", "2026-12-15", replaces=first)
            )
        with backend.unit(STUDY_A) as repos:
            listed = repos.decisions.list(project)
            read = repos.decisions.get(project, first.id)

        assert [(d.summary, d.superseded_by) for d in listed] == [
            ("First (sample)", successor.id),
            ("Later (sample)", None),
            ("Successor (sample)", None),
        ]
        assert listed[0].id == first.id and later.id == listed[1].id
        assert (successor.supersedes, read.superseded_by) == (first.id, successor.id)

    def test_a_decision_is_superseded_only_once(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            first = repos.decisions.add(project, a_decision(project))
        with backend.unit(STUDY_A) as repos:
            repos.decisions.add(project, a_decision(project, "Second (sample)", replaces=first))

        with pytest.raises(backend.refused):
            with backend.unit(STUDY_A) as repos:
                repos.decisions.add(project, a_decision(project, "Third (sample)", replaces=first))

        with backend.unit(STUDY_A) as repos:
            assert len(repos.decisions.list(project)) == 2

    def test_unknown_or_malformed_ids_find_nothing(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            assert repos.decisions.get(project, UNKNOWN) is None
            assert repos.decisions.get(project, "decision-1") is None

    def test_another_study_neither_reads_nor_records_decisions(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            decision = repos.decisions.add(project, a_decision(project))

        with backend.unit(STUDY_B) as repos:
            assert repos.decisions.list(project) == []
            assert repos.decisions.get(project, decision.id) is None
        with pytest.raises(ProjectNotFound):
            with backend.unit(STUDY_B) as repos:
                repos.decisions.add(project, a_decision(project))


class TestAlerts:
    def test_the_alerts_come_from_the_saved_data_and_the_opportunity(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE)
        with backend.unit(STUDY_A) as repos:
            assert repos.alerts.alerts_of(project) == []
            repos.technical_data.save(
                project,
                [
                    OLD_BUILDING,
                    TechnicalDatum(
                        "municipality", "LUGARNUEVO (PROVINCIAX)", Source.CATASTRO, None
                    ),
                ],
            )
        with backend.unit(STUDY_A) as repos:
            alerts = repos.alerts.alerts_of(project)

        assert [alert.code for alert in alerts] == ["pre_1980_building", "municipality_mismatch"]
        assert all(alert.message and alert.severity for alert in alerts)

    def test_another_study_sees_no_alerts(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE)
        with backend.unit(STUDY_A) as repos:
            repos.technical_data.save(project, [OLD_BUILDING])

        with backend.unit(STUDY_B) as repos:
            assert repos.alerts.alerts_of(project) == []
