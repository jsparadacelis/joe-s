"""PostgresTasks commitments on real Postgres (RGB-40): migration 028, RLS, constraints and
adapter methods for weekly commitments.

Names fixed here: `backend.app.tasks.infrastructure.postgres_tasks.PostgresTasks(conn)`:
- `list_commitments(project_id) -> list[Commitment]` in creation order;
- `get_commitment(project_id, task_id, week_start, lock=False) -> Commitment | None`;
- `add_commitment(project_id, commitment) -> Commitment` with the database id (`ProjectNotFound`
  if the project is not visible);
- `save_commitment(commitment)` updates who/when, withdrawal, miss cause and version.
Migration `028_tasks.sql`: `task_commitments` (see docs/plans/RGB-40/plan.md).
"""

import threading
import time
from dataclasses import replace
from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import RequestContext, Role
from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.errors import ProjectNotFound
from backend.app.tasks.domain.task import Task, TaskStatus
from backend.app.tasks.infrastructure.postgres_tasks import PostgresTasks

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
THIRD_CODE = "PRY-2026-003"
WEEK = date(2026, 12, 14)
OTHER_WEEK = date(2026, 12, 21)
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
CAUSE = "El cliente no envió la documentación (sample)"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        cursor = admin.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4), "
            "(%s, %s, 'Other study house (sample)', 4)",
            (STUDY_A, CODE, STUDY_A, OTHER_CODE, STUDY_B, THIRD_CODE),
        )
    return url


def project_id(url, code=CODE):
    ((found,),) = rows(url, "SELECT id::text FROM projects WHERE code = %s", (code,))
    return found


def a_task(**changes):
    task = Task(
        id="",
        project_id="",
        phase=4,
        title="Revisar la memoria del proyecto (sample)",
        assignee_id=None,
        status=TaskStatus.TODO,
        discard_reason=None,
        completed_on=None,
        created_by="demo-user",
        version=1,
    )
    return replace(task, **changes)


def a_commitment(**changes):
    commitment = Commitment(
        id="",
        project_id="",
        task_id="",
        week_start=WEEK,
        committed_by="demo-user",
        committed_at=NOW,
        withdrawn_at=None,
        miss_cause=None,
        cause_recorded_by=None,
        cause_recorded_at=None,
        version=1,
    )
    return replace(commitment, **changes)


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresTasks(conn))


def add_task(url, project_code=CODE, **changes):
    return run(
        url,
        lambda repo: repo.add_task(project_id(url, project_code), a_task(**changes)),
    )


def add(url, task_id, project_code=CODE, **changes):
    return run(
        url,
        lambda repo: repo.add_commitment(
            project_id(url, project_code), a_commitment(task_id=task_id, **changes)
        ),
    )


def insert_raw(url, task_id, **changes):
    values = {
        "study_id": STUDY_A,
        "project_id": project_id(url),
        "task_id": task_id,
        "week_start": WEEK,
        "committed_by": "demo-user",
        "committed_at": NOW,
        "version": 1,
        **changes,
    }
    columns = ", ".join(values)
    placeholders = ", ".join(
        ["%s::uuid" if col in ("project_id", "task_id") else "%s" for col in values]
    )
    rows(
        url,
        f"INSERT INTO task_commitments ({columns}) VALUES ({placeholders})",
        tuple(values.values()),
    )


class TestMigration:
    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'task_commitments' "
            "AND relnamespace = current_schema()::regnamespace",
        ) == [(True,)]

    def test_a_valid_row_is_accepted(self, url):
        task = add_task(url)
        insert_raw(url, task.id)

        assert rows(
            url,
            "SELECT week_start, committed_by, version FROM task_commitments",
        ) == [(WEEK, "demo-user", 1)]

    @pytest.mark.parametrize("week_start", [date(2026, 12, 15), date(2026, 12, 20)])
    def test_a_week_must_start_on_a_monday(self, url, week_start):
        task = add_task(url)

        with pytest.raises(psycopg.errors.CheckViolation):
            insert_raw(url, task.id, week_start=week_start)

    @pytest.mark.parametrize(
        "changes",
        [
            {"committed_by": ""},
            {"committed_by": "  "},
            {"version": 0},
            {"miss_cause": ""},
            {"miss_cause": "  "},
            {"miss_cause": "x" * 1001},
            {"miss_cause": CAUSE},
            {"miss_cause": CAUSE, "cause_recorded_by": "demo-user"},
            {"miss_cause": CAUSE, "cause_recorded_at": NOW},
            {"cause_recorded_by": "demo-user"},
            {"cause_recorded_at": NOW},
        ],
    )
    def test_the_rules_are_also_checked_by_the_database(self, url, changes):
        task = add_task(url)

        with pytest.raises(psycopg.errors.CheckViolation):
            insert_raw(url, task.id, **changes)

    def test_a_miss_cause_with_who_and_when_is_accepted(self, url):
        task = add_task(url)
        insert_raw(
            url,
            task.id,
            miss_cause=CAUSE,
            cause_recorded_by="demo-user",
            cause_recorded_at=NOW,
        )

        assert rows(
            url,
            "SELECT miss_cause, cause_recorded_by FROM task_commitments",
        ) == [(CAUSE, "demo-user")]

    def test_one_commitment_per_task_and_week(self, url):
        task = add_task(url)
        insert_raw(url, task.id)

        with pytest.raises(psycopg.errors.UniqueViolation):
            insert_raw(url, task.id)
        insert_raw(url, task.id, week_start=OTHER_WEEK)

        assert len(rows(url, "SELECT id FROM task_commitments")) == 2

    def test_the_task_must_belong_to_the_same_study_and_project(self, url):
        foreign_task = run(
            url,
            lambda repo: repo.add_task(project_id(url, THIRD_CODE), a_task()),
            study_id=STUDY_B,
        )
        other_project_task = add_task(url, project_code=OTHER_CODE)
        task = add_task(url)

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_raw(url, foreign_task.id)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_raw(url, other_project_task.id)
        insert_raw(url, task.id)

    def test_the_api_cannot_delete_a_commitment(self, url):
        task = add_task(url)
        saved = add(url, task.id)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with study_transaction(url, a_context()) as conn:
                conn.execute("DELETE FROM task_commitments WHERE id = %s::uuid", (saved.id,))

        assert len(rows(url, "SELECT id FROM task_commitments")) == 1


class TestCommitments:
    def test_add_returns_the_database_id_and_persists_every_field(self, url):
        task = add_task(url)
        saved = add(url, task.id)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert run(url, lambda repo: repo.get_commitment(project_id(url), task.id, WEEK)) == saved
        assert rows(
            url,
            "SELECT project_id::text, task_id::text, week_start, committed_by, "
            "withdrawn_at, miss_cause, cause_recorded_by, version FROM task_commitments",
        ) == [(project_id(url), task.id, WEEK, "demo-user", None, None, None, 1)]

    def test_list_is_in_creation_order_and_of_that_project(self, url):
        first_task = add_task(url)
        second_task = add_task(url)
        other_task = add_task(url, project_code=OTHER_CODE)
        first = add(url, first_task.id)
        second = add(url, second_task.id)
        add(url, other_task.id, project_code=OTHER_CODE)

        listed = run(url, lambda repo: repo.list_commitments(project_id(url)))

        assert [c.id for c in listed] == [first.id, second.id]

    def test_get_another_project_week_or_non_uuid_is_none(self, url):
        task = add_task(url)
        saved = add(url, task.id)

        assert (
            run(
                url,
                lambda repo: repo.get_commitment(project_id(url, OTHER_CODE), task.id, WEEK),
            )
            is None
        )
        assert (
            run(
                url,
                lambda repo: repo.get_commitment(project_id(url), task.id, OTHER_WEEK),
            )
            is None
        )
        assert (
            run(
                url,
                lambda repo: repo.get_commitment(project_id(url), "task-1", WEEK),
            )
            is None
        )
        assert (
            run(
                url,
                lambda repo: repo.get_commitment(project_id(url), saved.task_id, WEEK),
            )
            == saved
        )

    def test_save_updates_the_mutable_fields_and_the_timestamp(self, url):
        task = add_task(url)
        saved = add(url, task.id)
        ((first,),) = rows(url, "SELECT updated_at FROM task_commitments")
        time.sleep(0.05)

        withdrawn = replace(
            saved,
            committed_by="other-user",
            withdrawn_at=NOW,
            miss_cause=CAUSE,
            cause_recorded_by="other-user",
            cause_recorded_at=NOW,
            version=2,
        )
        run(url, lambda repo: repo.save_commitment(withdrawn))

        found = run(url, lambda repo: repo.get_commitment(project_id(url), task.id, WEEK))
        assert (
            found.committed_by,
            found.withdrawn_at,
            found.miss_cause,
            found.cause_recorded_by,
            found.cause_recorded_at,
            found.version,
            found.week_start,
            found.task_id,
        ) == (
            "other-user",
            NOW,
            CAUSE,
            "other-user",
            NOW,
            2,
            WEEK,
            task.id,
        )
        ((second,),) = rows(url, "SELECT updated_at FROM task_commitments")
        assert second > first

    def test_another_study_cannot_create_or_see_commitments(self, url):
        task = add_task(url)

        with pytest.raises(ProjectNotFound):
            run(
                url,
                lambda repo: repo.add_commitment(project_id(url), a_commitment(task_id=task.id)),
                study_id=STUDY_B,
            )
        saved = add(url, task.id)
        assert run(url, lambda repo: repo.list_commitments(project_id(url)), study_id=STUDY_B) == []
        assert (
            run(
                url,
                lambda repo: repo.get_commitment(project_id(url), task.id, WEEK),
                study_id=STUDY_B,
            )
            is None
        )
        run(
            url,
            lambda repo: repo.save_commitment(replace(saved, committed_by="Intruder (sample)")),
            study_id=STUDY_B,
        )
        assert rows(url, "SELECT committed_by FROM task_commitments") == [("demo-user",)]

    def test_lock_serializes_concurrent_writers_on_a_commitment(self, url):
        task = add_task(url)
        add(url, task.id)
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresTasks(conn).get_commitment(project_id(url), task.id, WEEK, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresTasks(conn).get_commitment(project_id(url), task.id, WEEK, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]
