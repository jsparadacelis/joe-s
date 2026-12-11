"""UpdatePackage (RGB-35) with simulated ports.

Names fixed here: UpdatePackage(packages, roles, audit_log).execute(context, code, fields) ->
UpdatePackageResult(package, error). Business rejections are RETURNED and audited (entity
"preliminary_package", action "update", outcome REJECTED, old {"phase": n}, new {"error": code});
only an unknown project is RAISED. Order: project (locked), phase 3 (PackageNotEditable),
edit authority (NoAuthority), validation.
"""

from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.domain.errors import NoAuthority
from backend.app.preliminary.application.update_package import UpdatePackage, UpdatePackageResult
from backend.app.preliminary.domain.errors import (
    InvalidPackageField,
    InvalidPackageRequest,
    PackageNotEditable,
    ProjectNotFound,
    UnknownPackageField,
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
def packages():
    port = create_autospec(PreliminaryPackages, spec_set=True, instance=True)
    port.get_project.return_value = a_project()
    port.get_package.return_value = {"alternatives": ["Old (sample)"]}
    return port


@pytest.fixture
def roles():
    port = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    port.roles_of.return_value = EDITOR
    return port


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def use_case(packages, roles, audit_log):
    return UpdatePackage(packages, roles, audit_log)


def test_unknown_project_is_raised(use_case, packages):
    packages.get_project.return_value = None

    with pytest.raises(ProjectNotFound):
        use_case.execute(a_context(), CODE, {"target_cost": 1})


def test_the_project_is_read_locked(use_case, packages):
    use_case.execute(a_context(), CODE, {"target_cost": 1})

    packages.get_project.assert_called_once_with(CODE, lock=True)


class TestSaving:
    def test_merges_the_changes_over_the_draft_and_saves(self, use_case, packages):
        result = use_case.execute(
            a_context(),
            CODE,
            {"target_cost": 300000, "materiality_links": ["https://example.test/a"]},
        )

        assert isinstance(result, UpdatePackageResult)
        assert result.error is None
        packages.save_package.assert_called_once_with(
            "project-1",
            {
                "alternatives": ["Old (sample)"],
                "target_cost": 300000,
                "materiality_links": ["https://example.test/a"],
                "client_approval": None,
            },
        )

    def test_an_architect_with_edition_can_save(self, use_case, roles):
        roles.roles_of.return_value = frozenset({ProjectRole.ARCHITECT})

        result = use_case.execute(a_context(Role.ARCHITECT), CODE, {"target_cost": 1})

        assert result.error is None
        assert result.package.permissions.can_edit is True
        assert result.package.permissions.can_promote is False

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_studio_management_saves_without_a_function_in_the_project(self, use_case, roles, role):
        roles.roles_of.return_value = frozenset()

        result = use_case.execute(a_context(role), CODE, {"target_cost": 1})

        assert result.error is None
        assert result.package.permissions.can_edit is True
        assert result.package.permissions.can_promote is False

    @pytest.mark.parametrize(
        "function",
        [ProjectRole.LICENSED_SIGNATORY, ProjectRole.SITE_MANAGEMENT, ProjectRole.SPONSOR],
    )
    def test_the_signing_functions_do_not_save(self, use_case, roles, packages, function):
        roles.roles_of.return_value = frozenset({function})

        result = use_case.execute(a_context(Role.ADMINISTRATION), CODE, {"target_cost": 1})

        assert isinstance(result.error, NoAuthority)
        packages.save_package.assert_not_called()

    def test_the_approval_is_kept_with_its_registrar_when_other_fields_change(
        self, use_case, packages
    ):
        packages.get_package.return_value = dict(FIELDS)

        use_case.execute(a_context(user_id="person-2"), CODE, {"target_cost": 1})

        saved = packages.save_package.call_args.args[1]
        assert saved["client_approval"] == {"date": "2026-12-01", "registered_by": "demo-user"}

    def test_a_registered_by_sent_by_the_client_is_rejected(self, use_case, packages):
        result = use_case.execute(
            a_context(),
            CODE,
            {"client_approval": {"date": "2026-12-01", "registered_by": "someone-else"}},
        )

        assert isinstance(result.error, InvalidPackageField)
        assert result.error.field == "client_approval"
        packages.save_package.assert_not_called()

    def test_saving_never_finalizes_nor_reads_the_frozen_version(self, use_case, packages):
        use_case.execute(a_context(), CODE, {"target_cost": 1})

        packages.finalize.assert_not_called()

    def test_the_person_who_records_the_approval_is_the_caller(self, use_case, packages):
        use_case.execute(
            a_context(user_id="person-1"), CODE, {"client_approval": {"date": "2026-12-01"}}
        )

        saved = packages.save_package.call_args.args[1]
        assert saved["client_approval"] == {"date": "2026-12-01", "registered_by": "person-1"}

    def test_a_null_approval_clears_it(self, use_case, packages):
        packages.get_package.return_value = dict(FIELDS)

        use_case.execute(a_context(), CODE, {"client_approval": None})

        assert packages.save_package.call_args.args[1]["client_approval"] is None

    def test_returns_the_package_as_a_get_would(self, use_case, packages):
        packages.get_package.return_value = dict(FIELDS)

        result = use_case.execute(a_context(), CODE, {"target_cost": 300000})

        assert result.package.fields["target_cost"] == 300000
        assert result.package.fields["alternatives"] == FIELDS["alternatives"]
        assert result.package.completeness.complete is True
        assert (result.package.permissions.can_edit, result.package.permissions.can_promote) == (
            True,
            True,
        )

    def test_the_edit_is_audited_with_the_old_and_new_values(self, use_case, audit_log):
        use_case.execute(a_context(), CODE, {"target_cost": 300000})

        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action) == (
            "preliminary_package",
            CODE,
            "update",
        )
        assert event.old_value == {"target_cost": None}
        assert event.new_value == {"target_cost": 300000}


class TestRejections:
    def assert_nothing_saved(self, packages):
        packages.save_package.assert_not_called()

    def test_outside_phase_3_is_409(self, use_case, packages, audit_log):
        packages.get_project.return_value = a_project(2)

        result = use_case.execute(a_context(), CODE, {"target_cost": 1})

        assert isinstance(result.error, PackageNotEditable)
        self.assert_nothing_saved(packages)
        (event,) = rejected(audit_log)
        assert (event.entity, event.action) == ("preliminary_package", "update")
        assert event.old_value == {"phase": 2}
        assert event.new_value == {"error": "package_not_editable"}

    # A partner or director of the studio edits any project (plan, rule 2), so they are not here;
    # a studio "project director" without that function in this project does not edit it.
    @pytest.mark.parametrize(
        "role", [Role.PROJECT_DIRECTOR, Role.ADMINISTRATION, Role.ARCHITECT, Role.TECHNICAL_LEAD]
    )
    def test_without_edition_it_is_403(self, use_case, roles, packages, audit_log, role):
        roles.roles_of.return_value = frozenset()

        result = use_case.execute(a_context(role), CODE, {"target_cost": 1})

        assert isinstance(result.error, NoAuthority)
        assert result.error.allowed == [
            "Socio",
            "Director",
            "Director de proyecto",
            "Líder técnico",
            "Arquitecto",
            "Colaborador de obra",
        ]
        self.assert_nothing_saved(packages)
        assert [e.new_value for e in rejected(audit_log)] == [{"error": "no_authority"}]

    def test_the_phase_is_checked_before_the_authority(self, use_case, packages, roles):
        packages.get_project.return_value = a_project(4)
        roles.roles_of.return_value = frozenset()

        assert isinstance(
            use_case.execute(a_context(), CODE, {"target_cost": 1}).error, PackageNotEditable
        )

    @pytest.mark.parametrize(
        "fields",
        [None, {}, [], "x", {"target_cost": 0}, {"materiality_links": ["not a url"]}],
    )
    def test_invalid_input_is_422_and_audited(self, use_case, packages, audit_log, fields):
        result = use_case.execute(a_context(), CODE, fields)

        assert isinstance(result.error, (InvalidPackageRequest, InvalidPackageField))
        self.assert_nothing_saved(packages)
        assert [e.new_value for e in rejected(audit_log)] == [
            {"error": result.error.code}  # type: ignore[attr-defined]
        ]

    def test_an_unknown_field_is_422(self, use_case, packages):
        result = use_case.execute(a_context(), CODE, {"unknown": 1})

        assert isinstance(result.error, UnknownPackageField)
        assert result.error.field == "unknown"
        self.assert_nothing_saved(packages)
