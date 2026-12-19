"""Contract of the project roles reader: `FakeProjectRoleReader` and `PostgresProjectMembers`."""

from backend.app.access.domain.project_roles import ProjectRole
from backend.tests.contracts.conftest import STUDY_A, STUDY_B

CODE = "PRY-2026-001"


def test_the_roles_of_a_user_in_a_project(backend):
    project = backend.add_project(STUDY_A, CODE)
    other = backend.add_project(STUDY_A, "PRY-2026-002")
    backend.assign(STUDY_A, project, "user-a", "project_director")
    backend.assign(STUDY_A, project, "user-a", "sponsor")
    backend.assign(STUDY_A, other, "user-b", "architect")

    with backend.unit(STUDY_A) as repos:
        assert repos.roles.roles_of(project, "user-a") == {
            ProjectRole.PROJECT_DIRECTOR,
            ProjectRole.SPONSOR,
        }
        assert repos.roles.roles_of(project, "user-b") == frozenset()
        assert repos.roles.roles_of(other, "user-b") == {ProjectRole.ARCHITECT}
        assert repos.roles.roles_of(project, "nobody") == frozenset()


def test_another_study_sees_no_roles_in_the_project(backend):
    project = backend.add_project(STUDY_A, CODE)
    backend.assign(STUDY_A, project, "user-a", "project_director")

    with backend.unit(STUDY_B) as repos:
        assert repos.roles.roles_of(project, "user-a") == frozenset()
