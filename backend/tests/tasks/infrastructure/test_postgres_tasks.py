"""PostgresTasks (RGB-40) on real Postgres: migration 028, RLS, constraints and adapter.

Names fixed here: `backend.app.tasks.infrastructure.postgres_tasks.PostgresTasks(conn)`:
- `get_project(code, lock=False) -> TaskProject | None` with `wip_limit`;
- `set_wip_limit(project_id, limit)`;
- `list_tasks(project_id) -> list[Task]` in creation order;
- `get_task(project_id, task_id, lock=False) -> Task | None` (non-uuid finds nothing);
- `add_task(project_id, task) -> Task` with the database id (`ProjectNotFound` if not visible);
- `save_task(task)` updates title, assignee, status, discard reason, completion date and version;
- `is_member(member_id) -> bool`: a non-revoked member of the current study.
Migration `028_tasks.sql`: `projects.wip_limit` and `project_tasks` (see docs/plans/RGB-40/plan.md).
"""

import threading
import time
from dataclasses import replace
from datetime import date

import psycopg
import pytest

from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR
from backend.app.study.domain.context import RequestContext, Role
from backend.app.tasks.domain.errors import ProjectNotFound
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import Task, TaskStatus
from backend.app.tasks.infrastructure.postgres_tasks import PostgresTasks

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
TITLE = "Revisar la memoria del proyecto (sample)"
REASON = "Ya no hace falta para el cliente (sample)"
COMPLETED = date(2026, 12, 16)


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        cursor = admin.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def member(url, study_id, email, status="active"):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, %s, 'architect', %s, 'seed') RETURNING id::text",
        (study_id, email, status),
    )
    return member_id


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
            "(%s, %s, 'Second house (sample)', 4)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE, STUDY_A, "PRY-2026-003"),
        )
    return url


@pytest.fixture
def owner(url):
    return member(url, STUDY_A, "owner@example.test")


@pytest.fixture
def foreign_owner(url):
    return member(url, STUDY_B, "foreign@example.test")


def project_id(url, code=CODE):
    ((found,),) = rows(url, "SELECT id::text FROM projects WHERE code = %s", (code,))
    return found


def a_task(**changes):
    task = Task(
        id="",
        project_id="",
        phase=4,
        title=TITLE,
        assignee_id=None,
        status=TaskStatus.TODO,
        discard_reason=None,
        completed_on=None,
        created_by="demo-user",
        version=1,
    )
    return replace(task, **changes)


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresTasks(conn))


def add(url, **changes):
    return run(url, lambda repo: repo.add_task(project_id(url), a_task(**changes)))


def insert_raw(url, values, *, study_id=STUDY_A, project_id=None):
    project = project_id or globals()["project_id"](url)
    columns = ", ".join(values)
    placeholders = ", ".join(["%s"] * len(values))
    rows(
        url,
        f"INSERT INTO project_tasks (study_id, project_id, {columns}) "
        f"VALUES (%s, %s::uuid, {placeholders})",
        (study_id, project, *values.values()),
    )


def raw(**changes):
    values = {
        "phase": 4,
        "title": TITLE,
        "status": "todo",
        "version": 1,
        "created_by": "demo-user",
    }
    values.update(changes)
    return values


class TestMigration:
    def test_the_migration_is_number_028(self):
        assert (MIGRATIONS_DIR / "028_tasks.sql").exists()

    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'project_tasks' "
            "AND relnamespace = current_schema()::regnamespace",
        ) == [(True,)]

    def test_the_project_wip_limit_defaults_to_four_and_ranges_from_1_to_20(self, url):
        assert rows(url, "SELECT wip_limit FROM projects WHERE code = %s", (CODE,)) == [(4,)]
        with pytest.raises(psycopg.errors.CheckViolation):
            rows(url, "UPDATE projects SET wip_limit = 0 WHERE code = %s", (CODE,))
        with pytest.raises(psycopg.errors.CheckViolation):
            rows(url, "UPDATE projects SET wip_limit = 21 WHERE code = %s", (CODE,))
        rows(url, "UPDATE projects SET wip_limit = 20 WHERE code = %s", (CODE,))
        assert rows(url, "SELECT wip_limit FROM projects WHERE code = %s", (CODE,)) == [(20,)]

    def test_a_valid_row_is_accepted(self, url, owner):
        insert_raw(url, raw(assignee_id=owner))

        assert rows(
            url,
            "SELECT phase, title, assignee_id::text, status, version FROM project_tasks",
        ) == [(4, TITLE, owner, "todo", 1)]

    @pytest.mark.parametrize(
        "changes",
        [
            {"phase": -1},
            {"phase": 8},
            {"title": ""},
            {"title": "  "},
            {"title": "x" * 301},
            {"status": "blocked"},
            {"version": 0},
            {"created_by": ""},
            {"created_by": "  "},
            {"status": "discarded"},
            {"status": "discarded", "discard_reason": "  "},
            {"status": "todo", "discard_reason": "No aplica (sample)"},
            {"status": "done"},
            {"status": "in_progress", "completed_on": COMPLETED},
        ],
    )
    def test_the_rules_are_also_checked_by_the_database(self, url, changes):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_raw(url, raw(**changes))

    def test_discarded_and_done_rows_keep_their_required_fields(self, url):
        insert_raw(url, raw(status="discarded", discard_reason=REASON))
        insert_raw(url, raw(status="done", completed_on=COMPLETED))

        assert rows(
            url,
            "SELECT status, discard_reason, completed_on FROM project_tasks ORDER BY status",
        ) == [("discarded", REASON, None), ("done", None, COMPLETED)]

    def test_the_assignee_must_be_a_member_of_the_same_study(self, url, foreign_owner):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_raw(url, raw(assignee_id=foreign_owner))

    def test_the_task_belongs_to_a_project_of_its_study(self, url):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_raw(url, raw(), project_id=project_id(url, OTHER_CODE))

    def test_the_api_cannot_delete_a_task(self, url, owner):
        saved = add(url, assignee_id=owner)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with study_transaction(url, a_context()) as conn:
                conn.execute("DELETE FROM project_tasks WHERE id = %s::uuid", (saved.id,))

        assert len(rows(url, "SELECT id FROM project_tasks")) == 1


class TestProject:
    def test_returns_id_code_phase_and_wip_limit(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == TaskProject(
            project_id(url), CODE, 4, 4
        )

    def test_unknown_code(self, url):
        assert run(url, lambda repo: repo.get_project("PRY-2026-999")) is None

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda repo: repo.get_project(CODE), study_id=STUDY_B) is None

    def test_lock_serializes_concurrent_writers(self, url):
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresTasks(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresTasks(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]

    def test_set_wip_limit_updates_only_the_visible_project(self, url):
        run(url, lambda repo: repo.set_wip_limit(project_id(url), 7))
        run(url, lambda repo: repo.set_wip_limit(project_id(url), 2), study_id=STUDY_B)

        assert rows(
            url, "SELECT wip_limit FROM projects WHERE id = %s::uuid", (project_id(url),)
        ) == [(7,)]
        assert run(url, lambda repo: repo.get_project(CODE)).wip_limit == 7


class TestTasks:
    def test_add_returns_the_database_id_and_persists_every_field(self, url, owner):
        saved = add(url, assignee_id=owner)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert run(url, lambda repo: repo.get_task(project_id(url), saved.id)) == saved
        assert rows(
            url,
            "SELECT project_id::text, phase, title, assignee_id::text, status, "
            "discard_reason, completed_on, created_by, version FROM project_tasks",
        ) == [(project_id(url), 4, TITLE, owner, "todo", None, None, "demo-user", 1)]

    def test_list_is_in_creation_order_and_only_of_that_project(self, url):
        first = add(url)
        second = add(url, title="Preparar el plano (sample)", phase=3)
        third = add(url)
        run(
            url,
            lambda repo: repo.add_task(
                project_id(url, "PRY-2026-003"), a_task(title="Otra (sample)")
            ),
        )

        listed = run(url, lambda repo: repo.list_tasks(project_id(url)))

        assert [t.id for t in listed] == [first.id, second.id, third.id]
        assert all(t.project_id == project_id(url) for t in listed)

    def test_get_a_task_of_another_project_or_non_uuid_is_none(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.get_task(project_id(url, OTHER_CODE), saved.id)) is None
        for task_id in ("task-1", "", "00000000-0000-0000-0000-000000000000"):
            assert (
                run(url, lambda repository, tid=task_id: repository.get_task(project_id(url), tid))
                is None
            )

    def test_save_updates_the_mutable_fields_and_the_timestamp(self, url, owner):
        saved = add(url)
        ((first,),) = rows(url, "SELECT updated_at FROM project_tasks")
        time.sleep(0.05)

        run(
            url,
            lambda repo: repo.save_task(
                replace(
                    saved,
                    title="Otro título (sample)",
                    assignee_id=owner,
                    status=TaskStatus.DISCARDED,
                    discard_reason=REASON,
                    completed_on=None,
                    version=2,
                )
            ),
        )

        found = run(url, lambda repo: repo.get_task(project_id(url), saved.id))
        assert (
            found.title,
            found.assignee_id,
            found.status,
            found.discard_reason,
            found.completed_on,
            found.version,
            found.phase,
            found.created_by,
        ) == (
            "Otro título (sample)",
            owner,
            TaskStatus.DISCARDED,
            REASON,
            None,
            2,
            4,
            "demo-user",
        )
        ((second,),) = rows(url, "SELECT updated_at FROM project_tasks")
        assert second > first

    def test_save_records_the_completion_day(self, url):
        saved = add(url, status=TaskStatus.IN_PROGRESS)

        run(
            url,
            lambda repo: repo.save_task(
                replace(
                    saved,
                    status=TaskStatus.DONE,
                    completed_on=COMPLETED,
                    version=2,
                )
            ),
        )

        found = run(url, lambda repo: repo.get_task(project_id(url), saved.id))
        assert (found.status, found.completed_on) == (TaskStatus.DONE, COMPLETED)

    def test_another_study_cannot_create_a_task(self, url):
        with pytest.raises(ProjectNotFound):
            run(url, lambda repo: repo.add_task(project_id(url), a_task()), study_id=STUDY_B)

        assert rows(url, "SELECT count(*) FROM project_tasks") == [(0,)]

    def test_another_study_sees_nothing_and_saves_nothing(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.list_tasks(project_id(url)), study_id=STUDY_B) == []
        assert (
            run(url, lambda repo: repo.get_task(project_id(url), saved.id), study_id=STUDY_B)
            is None
        )
        run(
            url,
            lambda repo: repo.save_task(replace(saved, title="Intruder (sample)")),
            study_id=STUDY_B,
        )
        assert rows(url, "SELECT title FROM project_tasks") == [(TITLE,)]


class TestMembers:
    def test_an_active_or_invited_member_of_the_study_is_a_member(self, url, owner):
        invited = member(url, STUDY_A, "invited@example.test", status="invited")

        assert run(url, lambda repo: repo.is_member(owner)) is True
        assert run(url, lambda repo: repo.is_member(invited)) is True

    def test_a_revoked_member_is_not(self, url):
        revoked = member(url, STUDY_A, "revoked@example.test", status="revoked")

        assert run(url, lambda repo: repo.is_member(revoked)) is False

    def test_a_member_of_another_study_is_not(self, url, foreign_owner):
        assert run(url, lambda repo: repo.is_member(foreign_owner)) is False

    @pytest.mark.parametrize("member_id", ["member-1", "", "00000000-0000-0000-0000-000000000000"])
    def test_anything_else_is_not(self, url, member_id):
        assert run(url, lambda repo: repo.is_member(member_id)) is False
