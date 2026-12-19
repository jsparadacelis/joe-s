"""Contract of the opportunity repositories: scorings, scoring settings, plan settings and
confirmed plans (`fake_opportunity` against `opportunity.infrastructure`)."""

from decimal import Decimal

import pytest

from backend.app.opportunity.domain.plan import ProjectType, Scale
from backend.app.opportunity.domain.project_plan import NewProjectPlan
from backend.app.opportunity.domain.scoring import (
    Criterion,
    NewScoring,
    Recommendation,
    ScoringSettings,
)
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"
WEEKS = (2, 2, 4, 5, 8, 40, 4)


def new_scoring(project, value=3, study_id=STUDY_A, score="60"):
    return NewScoring(
        study_id=study_id,
        project_id=project,
        project_code=CODE,
        ratings={c: value for c in Criterion},
        weights={c: Decimal("1.5") for c in Criterion},
        threshold=60,
        score=Decimal(score),
        recommendation=Recommendation.PURSUE,
        scored_by=USER,
    )


def new_plan(project, study_id=STUDY_A):
    return NewProjectPlan(
        study_id=study_id,
        project_id=project,
        project_type=ProjectType.INDUSTRIAL,
        scale=Scale.MEDIUM,
        weeks=WEEKS,
        confirmed_by=USER,
    )


class TestScorings:
    def test_gets_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE)

        with backend.unit(STUDY_A) as repos:
            found = repos.scorings.get_project(CODE)
            assert (found.id, found.study_id, found.code, found.current_phase) == (
                project,
                STUDY_A,
                CODE,
                0,
            )
        with backend.unit(STUDY_B) as repos:
            assert repos.scorings.get_project(CODE) is None

    def test_adds_versions_and_reads_the_latest_and_the_history(self, backend):
        project = backend.add_project(STUDY_A, CODE)

        with backend.unit(STUDY_A) as repos:
            assert repos.scorings.latest(project) is None
            assert repos.scorings.history(project) == []
            first = repos.scorings.add(new_scoring(project, 3))
        with backend.unit(STUDY_A) as repos:
            second = repos.scorings.add(new_scoring(project, 5, score="100"))
        with backend.unit(STUDY_A) as repos:
            latest = repos.scorings.latest(project)
            history = repos.scorings.history(project)

        assert (first.version, second.version) == (1, 2)
        assert (first.project_code, first.ratings, first.weights) == (
            CODE,
            {c: 3 for c in Criterion},
            {c: Decimal("1.5") for c in Criterion},
        )
        assert (first.score, first.recommendation, first.scored_by) == (
            Decimal("60"),
            Recommendation.PURSUE,
            USER,
        )
        assert first.scored_at.tzinfo is not None
        assert latest == second
        assert [scoring.version for scoring in history] == [2, 1]
        assert history[1] == first

    def test_another_study_neither_reads_nor_adds_scorings(self, backend):
        project = backend.add_project(STUDY_A, CODE)
        with backend.unit(STUDY_A) as repos:
            repos.scorings.add(new_scoring(project))

        with backend.unit(STUDY_B) as repos:
            assert repos.scorings.latest(project) is None
            assert repos.scorings.history(project) == []
        for study_of_the_row in (STUDY_A, STUDY_B):
            with pytest.raises(backend.refused):
                with backend.unit(STUDY_B) as repos:
                    repos.scorings.add(new_scoring(project, study_id=study_of_the_row))

        with backend.unit(STUDY_A) as repos:
            assert [scoring.version for scoring in repos.scorings.history(project)] == [1]


class TestScoringSettings:
    def test_none_until_saved_then_replaced_per_study(self, backend):
        first = ScoringSettings({c: Decimal("2") for c in Criterion}, 75)
        second = ScoringSettings({c: Decimal("0.25") for c in Criterion}, 40)

        with backend.unit(STUDY_A) as repos:
            assert repos.scoring_settings.get() is None
            repos.scoring_settings.save(first)
        with backend.unit(STUDY_A) as repos:
            assert repos.scoring_settings.get() == first
            repos.scoring_settings.save(second)
        with backend.unit(STUDY_A) as repos:
            assert repos.scoring_settings.get() == second
        with backend.unit(STUDY_B) as repos:
            assert repos.scoring_settings.get() is None


class TestPlanSettings:
    def test_saves_templates_and_factors_per_study(self, backend):
        with backend.unit(STUDY_A) as repos:
            assert repos.plan_settings.get_templates() == {}
            assert repos.plan_settings.get_scale_factors() == {}
            repos.plan_settings.save_template(ProjectType.INDUSTRIAL, WEEKS)
            repos.plan_settings.save_scale_factor(Scale.MEDIUM, Decimal("1.5"))
        with backend.unit(STUDY_A) as repos:
            repos.plan_settings.save_template(ProjectType.INDUSTRIAL, (9,) * 7)
            repos.plan_settings.save_scale_factor(Scale.LARGE, Decimal("2"))
        with backend.unit(STUDY_A) as repos:
            assert repos.plan_settings.get_templates() == {ProjectType.INDUSTRIAL: (9,) * 7}
            assert repos.plan_settings.get_scale_factors() == {
                Scale.MEDIUM: Decimal("1.5"),
                Scale.LARGE: Decimal("2"),
            }
        with backend.unit(STUDY_B) as repos:
            assert repos.plan_settings.get_templates() == {}
            assert repos.plan_settings.get_scale_factors() == {}


class TestProjectPlans:
    def test_a_startable_project_needs_its_opportunity(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE, project_type="industrial")
        backend.add_project(STUDY_A, "PRY-2026-002")

        with backend.unit(STUDY_A) as repos:
            found = repos.project_plans.get_project(CODE)
            assert repos.project_plans.get_project("PRY-2026-002") is None
        with backend.unit(STUDY_B) as repos:
            assert repos.project_plans.get_project(CODE) is None

        assert (found.id, found.study_id, found.code, found.current_phase) == (
            project,
            STUDY_A,
            CODE,
            0,
        )
        assert (found.project_type, found.client, found.location) == (
            ProjectType.INDUSTRIAL,
            "Client (sample)",
            "Town (sample)",
        )

    def test_adds_and_reads_the_confirmed_plan(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE)

        with backend.unit(STUDY_A) as repos:
            assert repos.project_plans.get(project) is None
            added = repos.project_plans.add(new_plan(project))
        with backend.unit(STUDY_A) as repos:
            read = repos.project_plans.get(project)

        assert read == added
        assert (read.project_code, read.project_type, read.scale, read.weeks) == (
            CODE,
            ProjectType.INDUSTRIAL,
            Scale.MEDIUM,
            WEEKS,
        )
        assert read.confirmed_by == USER
        assert read.confirmed_at.tzinfo is not None

    def test_saves_the_exit_content_of_phase_0_complete_and_approved(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE)

        with backend.unit(STUDY_A) as repos:
            repos.project_plans.save_exit_content(project, {"plan": {"weeks": list(WEEKS)}})
        with backend.unit(STUDY_A) as repos:
            deliverable = repos.lifecycle.get_deliverable(project, 0)

        assert deliverable.content == {"plan": {"weeks": list(WEEKS)}}
        assert (deliverable.complete, deliverable.approved) == (True, True)

    def test_another_study_neither_reads_nor_writes_the_plan(self, backend):
        project = backend.add_opportunity(STUDY_A, CODE)
        with backend.unit(STUDY_A) as repos:
            repos.project_plans.add(new_plan(project))

        with backend.unit(STUDY_B) as repos:
            assert repos.project_plans.get(project) is None
            repos.project_plans.save_exit_content(project, {"plan": "intruder"})
        for study_of_the_row in (STUDY_A, STUDY_B):
            with pytest.raises(backend.refused):
                with backend.unit(STUDY_B) as repos:
                    repos.project_plans.add(new_plan(project, study_id=study_of_the_row))

        with backend.unit(STUDY_A) as repos:
            assert repos.project_plans.get(project).scale is Scale.MEDIUM
            assert repos.lifecycle.get_deliverable(project, 0) is None
