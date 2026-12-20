"""Municipal procedure schema (RGB-37): migration 026, constraints, forced RLS and privileges.

Names fixed here: `backend/migrations/026_municipal_procedure.sql` creates
`municipal_procedures`, `municipal_requirements` and `municipal_requirement_tasks` with forced
RLS through `protect_study_table` and `REVOKE DELETE, TRUNCATE` for `rgb_app`; `deliverables`
gets the composite uniqueness needed by the corrections' foreign keys.
"""

import json
from datetime import date

import psycopg
import pytest
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
TODAY = date(2026, 12, 16)
PRESENTED = date(2026, 12, 1)
RECEIVED = date(2026, 12, 10)
DUE = date(2026, 12, 24)
DESCRIPTION = "Falta el plano de emplazamiento firmado (sample)"
LINK = "https://example.test/documents/basico"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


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
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE),
        )
    return url


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        cursor = admin.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def insert_procedure(
    url,
    *,
    study_id=STUDY_A,
    code=CODE,
    status="presented",
    presented_on=PRESENTED,
    granted_on=None,
    conditions=(),
    raw_conditions=None,
    version=1,
):
    payload = raw_conditions if raw_conditions is not None else json.dumps(list(conditions))
    with psycopg.connect(url, autocommit=True) as admin:
        row = admin.execute(
            "INSERT INTO municipal_procedures (study_id, project_id, status, presented_on, "
            "granted_on, license_conditions, version) "
            "SELECT study_id, id, %s, %s, %s, %s::jsonb, %s FROM projects "
            "WHERE study_id = %s AND code = %s RETURNING id::text",
            (status, presented_on, granted_on, payload, version, study_id, code),
        ).fetchone()
        return row[0]


def insert_deliverable(url, *, study_id=STUDY_A, code=CODE, status="issued", version=1):
    with psycopg.connect(url, autocommit=True) as admin:
        signatory = "'demo-user'" if status == "issued" else "NULL"
        issued_at = "now()" if status == "issued" else "NULL"
        return admin.execute(
            f"INSERT INTO deliverables (study_id, project_id, name, phase, status, version, "
            f"author, signatory, issued_at, folder_link) "
            f"SELECT study_id, id, 'Proyecto básico (sample)', 4, %s, %s, 'demo-user', "
            f"{signatory}, {issued_at}, %s FROM projects "
            f"WHERE study_id = %s AND code = %s RETURNING id::text",
            (status, version, LINK, study_id, code),
        ).fetchone()[0]


def insert_requirement(
    url,
    procedure_id,
    deliverable_id,
    *,
    description=DESCRIPTION,
    received_on=RECEIVED,
    due_on=DUE,
    status="open",
    completed_on=None,
    issued_version=1,
    correction_deliverable_id=None,
    correction_version=2,
    version=1,
    position=1,
):
    correction_deliverable_id = correction_deliverable_id or deliverable_id
    with psycopg.connect(url, autocommit=True) as admin:
        row = admin.execute(
            "INSERT INTO municipal_requirements (study_id, project_id, procedure_id, position, "
            "description, received_on, due_on, status, completed_on, issued_deliverable_id, "
            "issued_version, correction_deliverable_id, correction_version, version) "
            "SELECT study_id, project_id, id, %s, %s, %s, %s, %s, %s, %s::uuid, %s, "
            "%s::uuid, %s, %s FROM municipal_procedures WHERE id = %s::uuid RETURNING id::text",
            (
                position,
                description,
                received_on,
                due_on,
                status,
                completed_on,
                deliverable_id,
                issued_version,
                correction_deliverable_id,
                correction_version,
                version,
                procedure_id,
            ),
        ).fetchone()
        return row[0]


def insert_task(
    url, requirement_id, *, description="Aportar plano (sample)", done=False, position=1
):
    with psycopg.connect(url, autocommit=True) as admin:
        row = admin.execute(
            "INSERT INTO municipal_requirement_tasks (study_id, requirement_id, position, "
            "description, done) SELECT study_id, id, %s, %s, %s FROM municipal_requirements "
            "WHERE id = %s::uuid RETURNING id::text",
            (position, description, done, requirement_id),
        ).fetchone()
        return row[0]


def raw_task_insert(url, requirement_id, *, study_id=STUDY_A, description="x", done=False):
    rows(
        url,
        "INSERT INTO municipal_requirement_tasks (study_id, requirement_id, position, "
        "description, done) VALUES (%s, %s::uuid, 1, %s, %s)",
        (study_id, requirement_id, description, done),
    )


class TestMigration:
    def test_the_migration_is_number_026(self):
        assert (MIGRATIONS_DIR / "026_municipal_procedure.sql").exists()

    def test_the_three_tables_have_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relname, relforcerowsecurity FROM pg_class "
            "WHERE relname IN ('municipal_procedures', 'municipal_requirements', "
            "'municipal_requirement_tasks') "
            "AND relnamespace = current_schema()::regnamespace ORDER BY relname",
        ) == [
            ("municipal_procedures", True),
            ("municipal_requirement_tasks", True),
            ("municipal_requirements", True),
        ]

    def test_a_valid_progression_is_stored(self, url):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)
        task_id = insert_task(url, requirement_id)

        assert rows(
            url,
            "SELECT status, presented_on, granted_on, license_conditions, version "
            "FROM municipal_procedures WHERE id = %s::uuid",
            (procedure_id,),
        ) == [("presented", PRESENTED, None, [], 1)]
        assert rows(
            url,
            "SELECT description, received_on, due_on, status, completed_on, "
            "issued_deliverable_id::text, issued_version, correction_deliverable_id::text, "
            "correction_version, version FROM municipal_requirements WHERE id = %s::uuid",
            (requirement_id,),
        ) == [
            (
                DESCRIPTION,
                RECEIVED,
                DUE,
                "open",
                None,
                deliverable_id,
                1,
                deliverable_id,
                2,
                1,
            )
        ]
        assert rows(
            url,
            "SELECT description, done FROM municipal_requirement_tasks WHERE id = %s::uuid",
            (task_id,),
        ) == [("Aportar plano (sample)", False)]

    def test_a_granted_procedure_carries_date_and_non_empty_conditions(self, url):
        procedure_id = insert_procedure(
            url,
            status="granted",
            granted_on=TODAY,
            conditions=["Ejecutar con paneles (sample)"],
        )

        assert rows(
            url,
            "SELECT status, granted_on, license_conditions FROM municipal_procedures "
            "WHERE id = %s::uuid",
            (procedure_id,),
        ) == [("granted", TODAY, ["Ejecutar con paneles (sample)"])]

    @pytest.mark.parametrize("status", ["draft", "waiting", "closed"])
    def test_the_status_is_one_of_the_four(self, url, status):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_procedure(url, status=status)

    @pytest.mark.parametrize("version", [0, -1])
    def test_the_version_starts_at_1(self, url, version):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_procedure(url, version=version)

    @pytest.mark.parametrize(
        "changes",
        [
            {"status": "granted"},
            {"status": "granted", "granted_on": TODAY, "conditions": []},
            {"status": "granted", "granted_on": TODAY, "conditions": ["ok"], "presented_on": DUE},
            {"status": "presented", "granted_on": TODAY},
            {"status": "presented", "conditions": ["ok"]},
            {"raw_conditions": "{}"},
        ],
    )
    def test_license_fields_are_coherent_and_conditions_an_array(self, url, changes):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_procedure(url, **changes)

    def test_a_procedure_is_not_granted_before_it_is_presented(self, url):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_procedure(
                url, status="granted", presented_on=DUE, granted_on=PRESENTED, conditions=["ok"]
            )

    def test_only_one_procedure_per_project(self, url):
        insert_procedure(url)

        with pytest.raises(psycopg.errors.UniqueViolation):
            insert_procedure(url)

    def test_the_procedure_belongs_to_a_project_of_the_same_study(self, url):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with psycopg.connect(url, autocommit=True) as admin:
                admin.execute(
                    "INSERT INTO municipal_procedures (study_id, project_id, status, "
                    "presented_on) SELECT %s, id, 'presented', %s FROM projects WHERE code = %s",
                    (STUDY_B, PRESENTED, CODE),
                )

    @pytest.mark.parametrize(
        "changes",
        [
            {"description": "  "},
            {"description": "x" * 2001},
            {"received_on": DUE, "due_on": RECEIVED},
            {"status": "closed"},
            {"status": "open", "completed_on": TODAY},
            {"status": "corrected"},
            {"status": "corrected", "completed_on": PRESENTED},
            {"version": 0},
            {"issued_version": 1, "correction_version": 3},
            {"issued_version": 0, "correction_version": 1},
        ],
    )
    def test_requirement_constraints(self, url, changes):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)

        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.ForeignKeyViolation)):
            insert_requirement(url, procedure_id, deliverable_id, **changes)

    def test_a_requirement_links_to_its_procedures_project_and_a_deliverable_of_its_study(
        self, url
    ):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        foreign_deliverable = insert_deliverable(url, study_id=STUDY_B, code=OTHER_CODE)

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_requirement(url, procedure_id, foreign_deliverable, issued_version=1)
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_requirement(
                url,
                procedure_id,
                deliverable_id,
                correction_deliverable_id=foreign_deliverable,
            )

    @pytest.mark.parametrize("description", [" ", "x" * 501])
    def test_task_constraints(self, url, description):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)

        with pytest.raises(psycopg.errors.CheckViolation):
            insert_task(url, requirement_id, description=description)

    def test_tasks_need_a_requirement_of_the_same_study(self, url):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            raw_task_insert(url, requirement_id, study_id=STUDY_B)

    def test_a_task_done_flag_cannot_be_null(self, url):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)

        with pytest.raises(psycopg.errors.NotNullViolation):
            with psycopg.connect(url, autocommit=True) as admin:
                admin.execute(
                    "INSERT INTO municipal_requirement_tasks (study_id, requirement_id, "
                    "position, description, done) SELECT study_id, id, 1, 'x', NULL "
                    "FROM municipal_requirements WHERE id = %s::uuid",
                    (requirement_id,),
                )

    def test_the_api_cannot_delete_nor_truncate_the_tables(self, url):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)
        task_id = insert_task(url, requirement_id)

        for sql, params in (
            ("DELETE FROM municipal_requirement_tasks WHERE id = %s::uuid", (task_id,)),
            ("DELETE FROM municipal_requirements WHERE id = %s::uuid", (requirement_id,)),
            ("DELETE FROM municipal_procedures WHERE id = %s::uuid", (procedure_id,)),
            ("TRUNCATE municipal_requirement_tasks", ()),
            ("TRUNCATE municipal_requirements", ()),
            ("TRUNCATE municipal_procedures", ()),
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with study_transaction(url, a_context()) as conn:
                    conn.execute(sql, params)

        assert rows(url, "SELECT count(*) FROM municipal_procedures") == [(1,)]
        assert rows(url, "SELECT count(*) FROM municipal_requirements") == [(1,)]
        assert rows(url, "SELECT count(*) FROM municipal_requirement_tasks") == [(1,)]

    def test_another_study_cannot_see_the_rows(self, url):
        procedure_id = insert_procedure(url)
        deliverable_id = insert_deliverable(url)
        requirement_id = insert_requirement(url, procedure_id, deliverable_id)
        insert_task(url, requirement_id)

        for table in (
            "municipal_procedures",
            "municipal_requirements",
            "municipal_requirement_tasks",
        ):
            with study_transaction(url, a_context(STUDY_B)) as conn:
                assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
            with study_transaction(url, a_context(STUDY_A)) as conn:
                assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 1
