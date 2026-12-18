"""PromotePackage (RGB-35) with simulated ports.

Names fixed here: PromotePackage(packages, roles, promotion, audit_log).execute(context, code) ->
PromotePackageResult(package, transition, error). Business rejections are RETURNED and audited
(entity "preliminary_package", action "promote", REJECTED); an unknown project is RAISED. Order:
project (locked), phase 3 (PackageNotEditable), PROMOTE authority (NoAuthority), completeness
(IncompletePackage, a lifecycle IncompleteDeliverable). Success: finalize(project_id,
{"preliminary_package": stored}) then PromotionService.promote(context, code); audit
"preliminary_package/freeze" with the version. If promote rejects, PromotionRejected is raised.
"""

from unittest.mock import MagicMock, create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.application.promotion_service import PromotionService, Transition
from backend.app.lifecycle.domain.errors import IncompleteDeliverable, NoAuthority, NoNextPhase
from backend.app.preliminary.application.promote_package import (
    PromotePackage,
    PromotePackageResult,
)
from backend.app.preliminary.domain.errors import (
    IncompletePackage,
    PackageNotEditable,
    ProjectNotFound,
    PromotionRejected,
)
from backend.app.preliminary.domain.ports import PreliminaryPackages
from backend.app.study.domain.context import Role
from backend.tests.preliminary.application.support import (
    EDITOR,
    FIELDS,
    a_context,
    a_project,
    events,
    rejected,
)

CODE = "PRY-2026-001"


@pytest.fixture
def calls():
    return MagicMock()


@pytest.fixture
def packages(calls):
    port = create_autospec(PreliminaryPackages, spec_set=True, instance=True)
    port.get_project.return_value = a_project()
    port.get_package.return_value = dict(FIELDS)
    calls.attach_mock(port.finalize, "finalize")
    return port


@pytest.fixture
def roles():
    port = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    port.roles_of.return_value = EDITOR
    return port


@pytest.fixture
def promotion(calls):
    service = create_autospec(PromotionService, spec_set=True, instance=True)
    service.promote.return_value = Transition(True, "promote", 3, 4, 1, None)
    service.check_promotable.return_value = None
    calls.attach_mock(service.promote, "promote")
    return service


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def use_case(packages, roles, promotion, audit_log):
    return PromotePackage(packages, roles, promotion, audit_log)


def test_unknown_project_is_raised(use_case, packages):
    packages.get_project.return_value = None

    with pytest.raises(ProjectNotFound):
        use_case.execute(a_context(), CODE)


class TestSuccess:
    def test_finalizes_the_package_then_promotes(self, use_case, packages, calls):
        result = use_case.execute(a_context(), CODE)

        assert isinstance(result, PromotePackageResult)
        assert result.error is None
        packages.get_project.assert_called_once_with(CODE, lock=True)
        names = [c[0] for c in calls.mock_calls]
        assert names == ["finalize", "promote"]
        calls.finalize.assert_called_once_with("project-1", {"preliminary_package": FIELDS})
        calls.promote.assert_called_once_with(a_context(), CODE)

    def test_the_freeze_is_audited_with_the_version(self, use_case, audit_log):
        use_case.execute(a_context(), CODE)

        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action) == (
            "preliminary_package",
            CODE,
            "freeze",
        )
        assert event.old_value == {"phase": 3}
        assert event.new_value == {"frozen_version": 1}
        assert event.version == 1

    def test_returns_the_package_as_a_get_would_afterwards(self, use_case):
        result = use_case.execute(a_context(), CODE)

        assert (result.package.phase, result.package.frozen_version) == (4, 1)
        assert result.package.fields["alternatives"] == FIELDS["alternatives"]
        assert (result.package.permissions.can_edit, result.package.permissions.can_promote) == (
            False,
            False,
        )
        assert result.transition.frozen_version == 1

    def test_the_complete_stored_draft_is_frozen(self, use_case, packages):
        packages.get_package.return_value = {**FIELDS, "alternatives": ["Only one (sample)"]}

        use_case.execute(a_context(), CODE)

        assert packages.finalize.call_args.args[1]["preliminary_package"]["alternatives"] == [
            "Only one (sample)"
        ]


class TestRejections:
    def assert_nothing_done(self, packages, promotion):
        packages.finalize.assert_not_called()
        promotion.promote.assert_not_called()

    def test_outside_phase_3_is_409(self, use_case, packages, promotion, audit_log):
        packages.get_project.return_value = a_project(4)

        result = use_case.execute(a_context(), CODE)

        assert isinstance(result.error, PackageNotEditable)
        self.assert_nothing_done(packages, promotion)
        (event,) = rejected(audit_log)
        assert (event.entity, event.action) == ("preliminary_package", "promote")
        assert event.old_value == {"phase": 4}
        assert event.new_value == {"error": "package_not_editable"}

    @pytest.mark.parametrize(
        "roles_held",
        [
            frozenset(),
            frozenset({ProjectRole.ARCHITECT}),
            frozenset({ProjectRole.TECHNICAL_LEAD}),
            frozenset({ProjectRole.LICENSED_SIGNATORY}),
        ],
    )
    def test_without_the_project_director_function_it_is_403(
        self, use_case, packages, roles, promotion, audit_log, roles_held
    ):
        roles.roles_of.return_value = roles_held

        result = use_case.execute(a_context(Role.ARCHITECT), CODE)

        assert isinstance(result.error, NoAuthority)
        assert result.error.allowed == ["Director de proyecto"]
        self.assert_nothing_done(packages, promotion)
        assert [e.new_value for e in rejected(audit_log)] == [{"error": "no_authority"}]

    def test_the_phase_is_checked_before_the_authority(self, use_case, packages, roles):
        packages.get_project.return_value = a_project(2)
        roles.roles_of.return_value = frozenset()

        assert isinstance(use_case.execute(a_context(), CODE).error, PackageNotEditable)

    def test_an_incomplete_package_is_422_with_its_labels(
        self, use_case, packages, promotion, audit_log
    ):
        packages.get_package.return_value = {"alternatives": ["One (sample)"]}

        result = use_case.execute(a_context(), CODE)

        assert isinstance(result.error, IncompletePackage)
        assert isinstance(result.error, IncompleteDeliverable)
        assert result.error.missing == [
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        self.assert_nothing_done(packages, promotion)
        assert [e.new_value for e in rejected(audit_log)] == [{"error": "incomplete_deliverable"}]

    def test_the_promotion_service_preconditions_are_checked_first(
        self, use_case, packages, promotion, audit_log
    ):
        promotion.check_promotable.return_value = NoNextPhase()

        result = use_case.execute(a_context(), CODE)

        assert isinstance(result.error, NoNextPhase)
        self.assert_nothing_done(packages, promotion)
        assert [e.new_value for e in rejected(audit_log)] == [{"error": "no_next_phase"}]

    def test_a_service_rejection_after_finalizing_rolls_the_whole_transaction_back(
        self, use_case, packages, promotion
    ):
        promotion.promote.return_value = Transition(False, "promote", 3, 3, None, NoNextPhase())

        with pytest.raises(PromotionRejected) as raised:
            use_case.execute(a_context(), CODE)

        assert raised.value.code == "no_next_phase"
        packages.finalize.assert_called_once()

    def test_a_service_rejection_audits_no_freeze(self, use_case, promotion, audit_log):
        promotion.promote.return_value = Transition(False, "promote", 3, 3, None, NoNextPhase())

        with pytest.raises(PromotionRejected):
            use_case.execute(a_context(), CODE)

        assert [e for e in events(audit_log) if e.action == "freeze"] == []

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_studio_management_does_not_inherit_the_promotion(
        self, use_case, packages, roles, promotion, role
    ):
        roles.roles_of.return_value = frozenset()

        result = use_case.execute(a_context(role), CODE)

        assert isinstance(result.error, NoAuthority)
        self.assert_nothing_done(packages, promotion)

    def test_an_empty_package_is_422_with_the_four_labels(self, use_case, packages, promotion):
        packages.get_package.return_value = {}

        result = use_case.execute(a_context(), CODE)

        assert result.error.missing == [
            "Alternativas estudiadas",
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        self.assert_nothing_done(packages, promotion)
