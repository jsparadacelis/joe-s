"""Contract of the lifecycle repository: `FakeLifecycle` and `PostgresLifecycle`."""

from datetime import date, datetime, timezone

import pytest

from backend.app.lifecycle.domain.frozen_version import FrozenVersion
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.domain.promotion import Action, Promotion, PromotionOutcome
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"


def frozen(project, version=1, study_id=STUDY_A, phase=0):
    return FrozenVersion.create(
        study_id=study_id,
        project_id=project,
        phase=phase,
        version=version,
        content={"scoring": {"version": version}},
        frozen_by=USER,
    )


def discard(project, study_id=STUDY_A, outcome=PromotionOutcome.OK, at=None):
    return Promotion(
        study_id=study_id,
        project_id=project,
        action=Action.DO_NOT_PURSUE,
        from_phase=0,
        user_id=USER,
        reason="Out of scope (sample)",
        outcome=outcome,
        recorded_at=at,
    )


def promote(project, study_id=STUDY_A):
    return Promotion(
        study_id=study_id,
        project_id=project,
        action=Action.PROMOTE,
        from_phase=0,
        to_phase=1,
        user_id=USER,
    )


def test_gets_the_project_by_code_only_in_its_study(backend):
    project = backend.add_project(STUDY_A, CODE, phase=1)

    with backend.unit(STUDY_A) as repos:
        found = repos.lifecycle.get_project(CODE)
        assert (found.id, found.study_id, found.code, found.current_phase) == (
            project,
            STUDY_A,
            CODE,
            1,
        )
        assert (found.paused, found.next_milestone, found.next_milestone_on) == (False, None, None)
        assert repos.lifecycle.get_project("PRY-2026-999") is None
    with backend.unit(STUDY_B) as repos:
        assert repos.lifecycle.get_project(CODE) is None


def test_changes_the_phase_and_opens_the_deliverable_once(backend):
    project = backend.add_project(STUDY_A, CODE)

    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.get_deliverable(project, 1) is None
        repos.lifecycle.change_phase(project, 1)
        repos.lifecycle.open_deliverable(project, 1)
    with backend.unit(STUDY_A) as repos:
        repos.lifecycle.open_deliverable(project, 1)
    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.get_project(CODE).current_phase == 1
        deliverable = repos.lifecycle.get_deliverable(project, 1)

    assert (deliverable.phase, deliverable.content) == (1, {})
    assert (deliverable.complete, deliverable.approved) == (False, False)


def test_next_version_counts_the_frozen_versions_of_the_phase(backend):
    project = backend.add_project(STUDY_A, CODE)

    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.next_version(project, 0) == 1
        repos.lifecycle.freeze(frozen(project, 1))
        repos.lifecycle.freeze(frozen(project, 2))
    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.next_version(project, 0) == 3
        assert repos.lifecycle.next_version(project, 1) == 1


def test_the_discarding_decision_is_the_most_recent_successful_do_not_pursue(backend):
    project = backend.add_project(STUDY_A, CODE)
    earlier = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
    later = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)

    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.discarding_decision(project) is None
        repos.lifecycle.record_promotion(discard(project, outcome=PromotionOutcome.REJECTED))
        repos.lifecycle.record_promotion(discard(project, at=later))
        repos.lifecycle.record_promotion(discard(project, at=earlier))
        repos.lifecycle.record_promotion(promote(project))
    with backend.unit(STUDY_A) as repos:
        decision = repos.lifecycle.discarding_decision(project)

    assert (decision.action, decision.outcome, decision.recorded_at) == (
        Action.DO_NOT_PURSUE,
        PromotionOutcome.OK,
        later,
    )


def test_sets_the_next_milestone(backend):
    project = backend.add_project(STUDY_A, CODE)

    with backend.unit(STUDY_A) as repos:
        repos.lifecycle.set_next_milestone(
            project, NextMilestone("Kick-off (sample)", date(2027, 1, 15))
        )
    with backend.unit(STUDY_A) as repos:
        found = repos.lifecycle.get_project(CODE)

    assert (found.next_milestone, found.next_milestone_on) == (
        "Kick-off (sample)",
        date(2027, 1, 15),
    )


def test_a_failing_unit_of_work_leaves_everything_as_it_was(backend):
    project = backend.add_project(STUDY_A, CODE)

    with pytest.raises(RuntimeError):
        with backend.unit(STUDY_A) as repos:
            repos.lifecycle.change_phase(project, 1)
            repos.lifecycle.open_deliverable(project, 1)
            repos.lifecycle.freeze(frozen(project))
            raise RuntimeError("rollback")

    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.get_project(CODE).current_phase == 0
        assert repos.lifecycle.get_deliverable(project, 1) is None
        assert repos.lifecycle.next_version(project, 0) == 1


def test_another_study_sees_nothing_of_the_project(backend):
    project = backend.add_project(STUDY_A, CODE)
    with backend.unit(STUDY_A) as repos:
        repos.lifecycle.open_deliverable(project, 0)
        repos.lifecycle.freeze(frozen(project))
        repos.lifecycle.record_promotion(discard(project))

    with backend.unit(STUDY_B) as repos:
        assert repos.lifecycle.get_deliverable(project, 0) is None
        assert repos.lifecycle.next_version(project, 0) == 1
        assert repos.lifecycle.discarding_decision(project) is None


def test_another_study_changes_nothing_of_the_project(backend):
    project = backend.add_project(STUDY_A, CODE)

    with backend.unit(STUDY_B) as repos:
        repos.lifecycle.change_phase(project, 3)
        repos.lifecycle.open_deliverable(project, 3)
        repos.lifecycle.set_next_milestone(project, NextMilestone("Intruder", date(2027, 1, 1)))

    with backend.unit(STUDY_A) as repos:
        found = repos.lifecycle.get_project(CODE)
        assert (found.current_phase, found.next_milestone) == (0, None)
        assert repos.lifecycle.get_deliverable(project, 3) is None


@pytest.mark.parametrize("study_of_the_row", [STUDY_A, STUDY_B])
def test_another_study_cannot_freeze_or_record_promotions(backend, study_of_the_row):
    project = backend.add_project(STUDY_A, CODE)

    with pytest.raises(backend.refused):
        with backend.unit(STUDY_B) as repos:
            repos.lifecycle.freeze(frozen(project, study_id=study_of_the_row))
    with pytest.raises(backend.refused):
        with backend.unit(STUDY_B) as repos:
            repos.lifecycle.record_promotion(discard(project, study_id=study_of_the_row))

    with backend.unit(STUDY_A) as repos:
        assert repos.lifecycle.next_version(project, 0) == 1
        assert repos.lifecycle.discarding_decision(project) is None
