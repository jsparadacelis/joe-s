"""GetPackage (RGB-35) with simulated ports.

Names fixed here: GetPackage(packages, roles).read(context, code) -> ProjectPackage. Raises
ProjectNotFound (preliminary errors) and PackageNotFound (phase < 3). Phase 3: live package and
permissions. Phase > 3: the frozen version 1, read-only.
"""

from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.preliminary.application.get_package import GetPackage
from backend.app.preliminary.domain.errors import PackageNotFound, ProjectNotFound
from backend.app.preliminary.domain.ports import PreliminaryPackages
from backend.app.study.domain.context import Role
from backend.tests.preliminary.application.support import (
    EDITOR,
    FIELDS,
    a_context,
    a_project,
)


@pytest.fixture
def packages():
    port = create_autospec(PreliminaryPackages, spec_set=True, instance=True)
    port.get_project.return_value = a_project()
    port.get_package.return_value = dict(FIELDS)
    port.get_frozen.return_value = None
    return port


@pytest.fixture
def roles():
    port = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    port.roles_of.return_value = EDITOR
    return port


@pytest.fixture
def use_case(packages, roles):
    return GetPackage(packages, roles)


def test_unknown_project(use_case, packages):
    packages.get_project.return_value = None

    with pytest.raises(ProjectNotFound):
        use_case.read(a_context(), "PRY-2026-999")


@pytest.mark.parametrize("phase", [0, 1, 2])
def test_before_phase_3_there_is_no_package(use_case, packages, phase):
    packages.get_project.return_value = a_project(phase)

    with pytest.raises(PackageNotFound) as raised:
        use_case.read(a_context(), "PRY-2026-001")

    assert raised.value.code == "package_not_found"


def test_phase_3_returns_the_live_package_with_permissions(use_case):
    package = use_case.read(a_context(), "PRY-2026-001")

    assert (package.code, package.phase, package.frozen_version) == ("PRY-2026-001", 3, None)
    assert package.fields["alternatives"] == ["Rehabilitation (sample)"]
    assert package.fields["target_cost"] == 250000
    assert package.completeness.complete is True
    assert (package.permissions.can_edit, package.permissions.can_promote) == (True, True)


def test_reading_saves_nothing(use_case, packages):
    use_case.read(a_context(), "PRY-2026-001")

    assert [c for c in packages.method_calls if c[0] in ("save_package", "finalize")] == []


def test_an_editor_without_the_project_director_function_saves_but_does_not_promote(
    use_case, roles
):
    from backend.app.access.domain.project_roles import ProjectRole

    roles.roles_of.return_value = frozenset({ProjectRole.ARCHITECT})

    package = use_case.read(a_context(Role.ARCHITECT), "PRY-2026-001")

    assert (package.permissions.can_edit, package.permissions.can_promote) == (True, False)


def test_a_project_director_of_another_project_cannot_edit_or_promote(use_case, roles):
    roles.roles_of.return_value = frozenset()

    package = use_case.read(a_context(), "PRY-2026-001")

    assert (package.permissions.can_edit, package.permissions.can_promote) == (False, False)


def test_an_incomplete_package_is_editable_but_not_promotable(use_case, packages):
    packages.get_package.return_value = {"alternatives": ["One (sample)"]}

    package = use_case.read(a_context(), "PRY-2026-001")

    assert package.completeness.missing == [
        "Coste objetivo",
        "Materialidad e imágenes",
        "Aprobación del cliente",
    ]
    assert (package.permissions.can_edit, package.permissions.can_promote) == (True, False)


def test_phase_after_3_returns_the_frozen_version_read_only(use_case, packages):
    packages.get_project.return_value = a_project(4)
    packages.get_frozen.return_value = {"preliminary_package": dict(FIELDS)}

    package = use_case.read(a_context(), "PRY-2026-001")

    assert (package.phase, package.frozen_version) == (4, 1)
    assert package.fields["alternatives"] == ["Rehabilitation (sample)"]
    assert package.completeness.complete is True
    assert (package.permissions.can_edit, package.permissions.can_promote) == (False, False)
    packages.get_frozen.assert_called_once_with("project-1", 3)
