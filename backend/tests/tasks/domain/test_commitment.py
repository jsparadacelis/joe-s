"""Weekly commitments of tasks (RGB-40): pure rules for weeks, withdrawal and miss causes.

Names fixed here: `backend.app.tasks.domain.commitment` with `Commitment`, `CAUSE_LIMIT`,
`week_start_of`, `week_end`, `parse_week_start`, `allowed_commitment_week`, `can_withdraw`,
`can_record_cause`. Errors in `backend.app.tasks.domain.errors`.
"""

from datetime import date, datetime, timezone

import pytest

from backend.app.tasks.domain.commitment import (
    CAUSE_LIMIT,
    Commitment,
    allowed_commitment_week,
    can_record_cause,
    can_withdraw,
    committable_weeks,
    parse_week_start,
    week_end,
    week_start_of,
)
from backend.app.tasks.domain.errors import (
    CommitmentAlreadyFulfilled,
    CommitmentNotActive,
    InvalidField,
    MissCauseTooEarly,
    WithdrawalClosed,
)
from backend.app.tasks.domain.task import Task, TaskStatus

WEEK = date(2026, 12, 14)  # Monday
MONDAY = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
CAUSE = "El cliente no envió la documentación (sample)"


def a_commitment(**changes):
    commitment = Commitment(
        id="commitment-1",
        project_id="project-1",
        task_id="task-1",
        week_start=WEEK,
        committed_by="demo-user",
        committed_at=MONDAY,
        withdrawn_at=None,
        miss_cause=None,
        cause_recorded_by=None,
        cause_recorded_at=None,
        version=1,
    )
    return commitment.__class__(**{**commitment.__dict__, **changes})


def a_task(status=TaskStatus.TODO, **changes):
    task = Task(
        id="task-1",
        project_id="project-1",
        phase=4,
        title="Preparar la memoria (sample)",
        assignee_id=None,
        status=status,
        discard_reason=None,
        completed_on=None,
        created_by="demo-user",
        version=1,
    )
    return Task(**{**task.__dict__, **changes})


class TestWeeks:
    def test_week_starts_on_monday_and_ends_on_sunday(self):
        assert week_start_of(date(2026, 12, 16)) == date(2026, 12, 14)
        assert week_start_of(date(2026, 12, 14)) == date(2026, 12, 14)
        assert week_start_of(date(2026, 12, 20)) == date(2026, 12, 14)
        assert week_end(WEEK) == date(2026, 12, 20)

    def test_week_spanning_the_year_change(self):
        assert week_start_of(date(2027, 1, 1)) == date(2026, 12, 28)
        assert week_start_of(date(2026, 12, 31)) == date(2026, 12, 28)
        assert week_end(date(2026, 12, 28)) == date(2027, 1, 3)

    def test_parse_accepts_a_monday_date_or_iso_string(self):
        assert parse_week_start("week_start", WEEK) == WEEK
        assert parse_week_start("week_start", "2026-12-14") == WEEK

    @pytest.mark.parametrize("value", [None, "", "2026-12-16", "14/12/2026", "2026-02-30", 12])
    def test_parse_rejects_non_monday_or_malformed_dates(self, value):
        with pytest.raises(InvalidField) as raised:
            parse_week_start("week_start", value)

        assert raised.value.field == "week_start"

    def test_only_the_current_or_next_week_can_be_committed(self):
        today = date(2026, 12, 16)

        assert allowed_commitment_week(today, date(2026, 12, 14)) is True
        assert allowed_commitment_week(today, date(2026, 12, 21)) is True
        assert allowed_commitment_week(today, date(2026, 12, 7)) is False
        assert allowed_commitment_week(today, date(2026, 12, 28)) is False

    def test_withdrawal_is_open_until_thursday_and_closed_from_friday(self):
        assert can_withdraw(WEEK, date(2026, 12, 14)) is True
        assert can_withdraw(WEEK, date(2026, 12, 17)) is True  # Thursday
        assert can_withdraw(WEEK, date(2026, 12, 18)) is False  # Friday
        assert can_withdraw(WEEK, date(2026, 12, 20)) is False
        assert can_withdraw(WEEK, date(2026, 12, 25)) is False

    def test_the_miss_cause_is_accepted_from_friday_on(self):
        assert can_record_cause(WEEK, date(2026, 12, 17)) is False
        assert can_record_cause(WEEK, date(2026, 12, 18)) is True
        assert can_record_cause(WEEK, date(2026, 12, 20)) is True
        assert can_record_cause(WEEK, date(2026, 12, 21)) is True


class TestCommitment:
    def test_a_new_commitment_starts_active_version_1(self):
        commitment = Commitment.commit(
            project_id="project-1",
            task_id="task-1",
            week_start=WEEK,
            committed_by=" demo-user ",
            now=MONDAY,
        )

        assert (commitment.id, commitment.version, commitment.committed_by) == (
            "",
            1,
            "demo-user",
        )
        assert commitment.active is True
        assert (commitment.withdrawn_at, commitment.miss_cause) == (None, None)

    @pytest.mark.parametrize("week_start", [date(2026, 12, 15), date(2026, 12, 13)])
    def test_a_commitment_must_start_on_a_monday(self, week_start):
        with pytest.raises(InvalidField) as raised:
            Commitment.commit(
                project_id="project-1",
                task_id="task-1",
                week_start=week_start,
                committed_by="demo-user",
                now=MONDAY,
            )

        assert raised.value.field == "week_start"

    def test_withdrawing_before_friday_keeps_the_row_and_bumps_the_version(self):
        friday = date(2026, 12, 18)
        now = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)

        withdrawn = a_commitment().withdraw(now, date(2026, 12, 17))

        assert withdrawn.withdrawn_at == now
        assert withdrawn.version == 2
        assert withdrawn.active is False
        assert withdrawn.id == "commitment-1"
        with pytest.raises(WithdrawalClosed):
            a_commitment().withdraw(now, friday)

    def test_withdrawing_an_inactive_commitment_is_rejected(self):
        with pytest.raises(CommitmentNotActive):
            a_commitment(withdrawn_at=MONDAY).withdraw(MONDAY, date(2026, 12, 15))

    def test_recommitting_reuses_the_row_and_clears_the_withdrawal(self):
        now = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
        withdrawn = a_commitment(withdrawn_at=MONDAY, version=2)

        recommitted = withdrawn.recommit("other-user", now)

        assert (recommitted.id, recommitted.version, recommitted.committed_by) == (
            "commitment-1",
            3,
            "other-user",
        )
        assert recommitted.withdrawn_at is None
        assert recommitted.committed_at == now
        assert recommitted.active is True

    def test_committing_an_active_commitment_again_is_idempotent(self):
        active = a_commitment()

        assert active.recommit("other-user", MONDAY) is active

    def test_a_fulfilled_commitment_was_finished_in_that_week_or_before(self):
        commitment = a_commitment()

        assert commitment.fulfilled_by(a_task(completed_on=date(2026, 12, 10))) is True
        assert commitment.fulfilled_by(a_task(completed_on=date(2026, 12, 14))) is True
        assert commitment.fulfilled_by(a_task(completed_on=date(2026, 12, 20))) is True
        assert commitment.fulfilled_by(a_task(completed_on=date(2026, 12, 21))) is False
        assert commitment.fulfilled_by(a_task(status=TaskStatus.IN_PROGRESS)) is False

    @pytest.mark.parametrize("cause", ["", "   ", None, 12])
    def test_the_miss_cause_is_required(self, cause):
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        with pytest.raises(InvalidField) as raised:
            a_commitment().record_cause(cause, by="demo-user", now=friday, today=friday.date())

        assert raised.value.field == "cause"

    def test_the_miss_cause_has_a_limit(self):
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        with pytest.raises(InvalidField):
            a_commitment().record_cause(
                "x" * (CAUSE_LIMIT + 1), by="demo-user", now=friday, today=friday.date()
            )

    def test_a_miss_cause_is_recorded_from_friday_and_keeps_the_cause(self):
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        recorded = a_commitment().record_cause(
            f"  {CAUSE}  ", by="demo-user", now=friday, today=friday.date()
        )

        assert (recorded.miss_cause, recorded.cause_recorded_by, recorded.cause_recorded_at) == (
            CAUSE,
            "demo-user",
            friday,
        )
        assert recorded.version == 2

    def test_a_miss_cause_is_rejected_before_friday(self):
        thursday = datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc)

        with pytest.raises(MissCauseTooEarly):
            a_commitment().record_cause(CAUSE, by="demo-user", now=thursday, today=thursday.date())

    def test_a_miss_cause_needs_an_active_commitment(self):
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        with pytest.raises(CommitmentNotActive):
            a_commitment(withdrawn_at=MONDAY).record_cause(
                CAUSE, by="demo-user", now=friday, today=friday.date()
            )

    def test_a_fulfilled_commitment_does_not_accept_a_miss_cause(self):
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        with pytest.raises(CommitmentAlreadyFulfilled):
            a_commitment().record_cause(
                CAUSE,
                by="demo-user",
                now=friday,
                today=friday.date(),
                task=a_task(status=TaskStatus.DONE, completed_on=date(2026, 12, 16)),
            )


class TestCommittableWeeks:
    def test_the_editor_sees_the_current_and_next_week_for_a_committable_task(self):
        today = date(2026, 12, 16)

        assert committable_weeks(a_task(), can_edit_project=True, current_phase=4, today=today) == (
            WEEK,
            date(2026, 12, 21),
        )

    def test_weeks_already_committed_are_excluded(self):
        assert committable_weeks(
            a_task(),
            can_edit_project=True,
            current_phase=4,
            today=date(2026, 12, 16),
            committed_weeks={WEEK},
        ) == (date(2026, 12, 21),)

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_have_no_committable_weeks(self, status):
        assert (
            committable_weeks(
                a_task(status=status),
                can_edit_project=True,
                current_phase=4,
                today=date(2026, 12, 16),
            )
            == ()
        )

    def test_an_editor_only_commits_tasks_of_the_current_phase(self):
        assert (
            committable_weeks(
                a_task(phase=3),
                can_edit_project=True,
                current_phase=4,
                today=date(2026, 12, 16),
            )
            == ()
        )

    def test_without_edition_permission_there_are_no_committable_weeks(self):
        assert (
            committable_weeks(
                a_task(), can_edit_project=False, current_phase=4, today=date(2026, 12, 16)
            )
            == ()
        )
