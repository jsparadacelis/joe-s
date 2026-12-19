"""Contract of the drafts kept in deliverables: `FakeBriefs`/`PostgresBriefs` (phase 2 brief)
and `FakePreliminaryPackages`/`PostgresPreliminaryPackages` (phase 3 package)."""

from backend.app.lifecycle.domain.frozen_version import FrozenVersion
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"
BRIEF = {"needs": "Needs (sample)", "target_budget": 250000, "client_approval": "email"}
PACKAGE = {
    "alternatives": ["Rehabilitation (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/a"],
    "client_approval": {"date": "2026-12-01", "registered_by": USER},
}


def freeze(backend, project, phase, content, version=1):
    with backend.unit(STUDY_A) as repos:
        repos.lifecycle.freeze(
            FrozenVersion.create(
                study_id=STUDY_A,
                project_id=project,
                phase=phase,
                version=version,
                content=content,
                frozen_by=USER,
            )
        )


class TestBriefs:
    def test_finds_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=2)

        with backend.unit(STUDY_A) as repos:
            found = repos.briefs.get_project(CODE)
            assert (found.id, found.code, found.current_phase) == (project, CODE, 2)
            assert repos.briefs.get_project("PRY-2026-999") is None
        with backend.unit(STUDY_B) as repos:
            assert repos.briefs.get_project(CODE) is None
            assert repos.briefs.get_project(CODE, lock=True) is None

    def test_an_empty_draft_then_saves_and_merges_it(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=2)

        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_brief(project) == {}
            repos.briefs.save_brief(project, BRIEF)
        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_brief(project) == BRIEF
            repos.briefs.save_brief(project, {**BRIEF, "needs": "Changed (sample)"})
        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_brief(project) == {**BRIEF, "needs": "Changed (sample)"}
            assert repos.lifecycle.get_deliverable(project, 2).complete is False

    def test_finalize_replaces_the_content_and_completes_the_deliverable(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=2)
        with backend.unit(STUDY_A) as repos:
            repos.briefs.save_brief(project, BRIEF)

        with backend.unit(STUDY_A) as repos:
            repos.briefs.finalize(project, {"brief": BRIEF, "technical_data": {"data": []}})
        with backend.unit(STUDY_A) as repos:
            deliverable = repos.lifecycle.get_deliverable(project, 2)

        assert deliverable.content == {"brief": BRIEF, "technical_data": {"data": []}}
        assert (deliverable.complete, deliverable.approved) == (True, True)

    def test_the_frozen_content_is_the_latest_version(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=2)
        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_frozen(project, 2) is None
        freeze(backend, project, 2, {"brief": {"needs": "First"}}, version=1)
        freeze(backend, project, 2, {"brief": {"needs": "Second"}}, version=2)

        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_frozen(project, 2) == {"brief": {"needs": "Second"}}
            assert repos.briefs.get_frozen(project, 3) is None

    def test_another_study_neither_reads_nor_writes_the_draft(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=2)
        with backend.unit(STUDY_A) as repos:
            repos.briefs.save_brief(project, BRIEF)
        freeze(backend, project, 2, {"brief": BRIEF})

        with backend.unit(STUDY_B) as repos:
            assert repos.briefs.get_brief(project) == {}
            assert repos.briefs.get_frozen(project, 2) is None
            repos.briefs.save_brief(project, {"needs": "Intruder"})
            repos.briefs.finalize(project, {"brief": {"needs": "Intruder"}})

        with backend.unit(STUDY_A) as repos:
            assert repos.briefs.get_brief(project) == BRIEF
            assert repos.lifecycle.get_deliverable(project, 2).complete is False


class TestPreliminaryPackages:
    def test_finds_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)

        with backend.unit(STUDY_A) as repos:
            found = repos.packages.get_project(CODE)
            assert (found.id, found.code, found.current_phase) == (project, CODE, 3)
            assert repos.packages.get_project("PRY-2026-999") is None
        with backend.unit(STUDY_B) as repos:
            assert repos.packages.get_project(CODE, lock=True) is None

    def test_an_empty_package_then_saves_and_replaces_it(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)

        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_package(project) == {}
            repos.packages.save_package(project, PACKAGE)
        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_package(project) == PACKAGE
            repos.packages.save_package(project, {**PACKAGE, "client_approval": None})
        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_package(project) == {**PACKAGE, "client_approval": None}

    def test_a_decimal_cost_keeps_its_cents(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)

        with backend.unit(STUDY_A) as repos:
            repos.packages.save_package(project, {**PACKAGE, "target_cost": 1200.5})
        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_package(project)["target_cost"] == 1200.5

    def test_finalize_completes_the_phase_3_deliverable(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)

        with backend.unit(STUDY_A) as repos:
            repos.packages.finalize(project, {"preliminary_package": PACKAGE})
        with backend.unit(STUDY_A) as repos:
            deliverable = repos.lifecycle.get_deliverable(project, 3)

        assert deliverable.content == {"preliminary_package": PACKAGE}
        assert (deliverable.complete, deliverable.approved) == (True, True)

    def test_the_frozen_content_is_the_latest_version(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)
        freeze(backend, project, 3, {"preliminary_package": {"target_cost": 1}}, version=1)
        freeze(backend, project, 3, {"preliminary_package": {"target_cost": 2}}, version=2)

        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_frozen(project, 3) == {
                "preliminary_package": {"target_cost": 2}
            }

    def test_another_study_neither_reads_nor_writes_the_package(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=3)
        with backend.unit(STUDY_A) as repos:
            repos.packages.save_package(project, PACKAGE)
        freeze(backend, project, 3, {"preliminary_package": PACKAGE})

        with backend.unit(STUDY_B) as repos:
            assert repos.packages.get_package(project) == {}
            assert repos.packages.get_frozen(project, 3) is None
            repos.packages.save_package(project, {**PACKAGE, "target_cost": 1})
            repos.packages.finalize(project, {"preliminary_package": {}})

        with backend.unit(STUDY_A) as repos:
            assert repos.packages.get_package(project) == PACKAGE
            assert repos.lifecycle.get_deliverable(project, 3) is None
