"""Reports and runs on real Postgres (RGB-42): migration 029, RLS, immutability, concurrency."""

import threading
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest
from psycopg import errors

from backend.app.shared.db import study_transaction
from backend.app.weekly_report.domain.report import NewRun, ProjectText, RunResult
from backend.app.weekly_report.infrastructure.postgres_weekly_reports import (
    PostgresAiRuns,
    PostgresWeeklyReports,
)
from backend.tests.weekly_report.support import NOW, WEEK, a_context

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CONTENT = {"summary": "Hay 1 proyecto.", "sections": {}, "unavailable": [], "omitted": []}
DONE = RunResult(finished_at=NOW, output="{}", model="claude-opus-5-6", input_tokens=9)
FAILED = RunResult(finished_at=NOW, failure_reason="timeout", failure_detail="APITimeoutError")


def admin(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as conn:
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def unit(url, study_id=STUDY_A):
    return study_transaction(url, a_context(study_id=study_id))


def a_run(week=WEEK, started_at=NOW):
    return NewRun(week, "weekly-report/1", "claude-opus-5-6", {"a": 1}, "demo-user", started_at)


def started(url, study_id=STUDY_A, **changes):
    with unit(url, study_id) as conn:
        return PostgresAiRuns(conn).start(a_run(**changes))


def saved(url, study_id=STUDY_A, week=WEEK):
    run_id = started(url, study_id, week=week)
    with unit(url, study_id) as conn:
        assert PostgresAiRuns(conn).finish(run_id, DONE)
        return PostgresWeeklyReports(conn).save_draft(week, CONTENT, run_id, NOW)


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    admin(
        url,
        "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
        (STUDY_A, STUDY_B),
    )
    return url


def test_a_report_is_saved_read_and_replaced(url):
    first = saved(url)
    second = saved(url)

    with unit(url) as conn:
        found = PostgresWeeklyReports(conn).get(WEEK)

    assert (first.version, second.version) == (1, 2)
    assert found == second
    assert (found.status, found.content, found.generated_at) == ("draft", CONTENT, NOW)
    assert (found.model, found.instructions_version) == ("claude-opus-5-6", "weekly-report/1")


def test_a_report_that_is_not_a_draft_is_not_replaced(url):
    saved(url)
    admin(url, "UPDATE weekly_reports SET status = 'reviewed'")
    run_id = started(url)

    with unit(url) as conn:
        assert PostgresWeeklyReports(conn).save_draft(WEEK, CONTENT, run_id, NOW) is None


def test_the_list_is_newest_first(url):
    saved(url, week=WEEK - timedelta(days=7))
    saved(url)

    with unit(url) as conn:
        weeks = [report.week_start for report in PostgresWeeklyReports(conn).list()]

    assert weeks == [WEEK, WEEK - timedelta(days=7)]


def test_each_study_only_sees_its_own_reports_runs_and_names(url):
    saved(url)
    admin(
        url,
        "INSERT INTO projects (study_id, code, name, current_phase, next_milestone) VALUES "
        "(%s, 'PRY-2026-001', 'House A (sample)', 4, 'Permit (sample)'), "
        "(%s, 'PRY-2026-001', 'House B (sample)', 4, NULL)",
        (STUDY_A, STUDY_B),
    )

    with unit(url, STUDY_B) as conn:
        reports = PostgresWeeklyReports(conn)
        assert reports.get(WEEK) is None
        assert reports.list() == []
        assert conn.execute("SELECT count(*) FROM ai_runs").fetchone() == (0,)
        assert reports.project_texts(["PRY-2026-001", "PRY-2026-404"]) == {
            "PRY-2026-001": ProjectText("House B (sample)", None)
        }
    assert saved(url, STUDY_B).version == 1


def test_a_study_cannot_write_a_run_or_a_report_for_another(url):
    foreign_run = started(url, STUDY_B)

    with pytest.raises(errors.InsufficientPrivilege), unit(url) as conn:
        conn.execute(
            "INSERT INTO ai_runs (study_id, agent, week_start, instructions_version, "
            "requested_model, input, started_by, started_at) "
            "VALUES (%s, 'x', %s, 'x', 'x', '{}', 'x', now())",
            (STUDY_B, WEEK),
        )
    with pytest.raises(errors.ForeignKeyViolation), unit(url) as conn:
        PostgresWeeklyReports(conn).save_draft(WEEK, CONTENT, foreign_run, NOW)
    with unit(url) as conn:
        assert PostgresAiRuns(conn).finish(foreign_run, DONE) is False


@pytest.mark.parametrize("result", [DONE, FAILED])
def test_a_finished_run_is_closed_once_and_for_all(url, result):
    run_id = started(url)
    with unit(url) as conn:
        assert PostgresAiRuns(conn).finish(run_id, result) is True
        assert PostgresAiRuns(conn).finish(run_id, FAILED) is False

    with pytest.raises(errors.RaiseException), unit(url) as conn:
        conn.execute("UPDATE ai_runs SET output = 'rewritten'")
    with pytest.raises(errors.RaiseException):  # not even the owner of the table
        admin(url, "UPDATE ai_runs SET output = 'rewritten'")
    with pytest.raises(errors.RaiseException):
        admin(url, "DELETE FROM ai_runs")


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM ai_runs",
        "DELETE FROM weekly_reports",
        "TRUNCATE ai_runs CASCADE",
        "UPDATE ai_runs SET input = '{}'",
        "UPDATE ai_runs SET started_by = 'other'",
        "UPDATE ai_runs SET instructions_version = 'other'",
    ],
)
def test_the_api_cannot_delete_nor_rewrite_what_was_sent(url, sql):
    started(url)

    with pytest.raises(errors.InsufficientPrivilege), unit(url) as conn:
        conn.execute(sql)


def test_only_one_run_per_week_and_study_at_a_time(url):
    assert started(url) is not None
    assert started(url) is None
    assert started(url, week=WEEK + timedelta(days=7)) is not None
    assert started(url, STUDY_B) is not None


def test_two_simultaneous_starts_let_only_one_through(url):
    barrier = threading.Barrier(2)
    found = []

    def start():
        barrier.wait(timeout=10)
        found.append(started(url))

    threads = [threading.Thread(target=start) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert len(found) == 2
    assert sum(run is None for run in found) == 1


def test_a_dead_run_is_closed_as_interrupted_and_frees_the_week(url):
    old = started(url, started_at=NOW - timedelta(hours=1))

    with unit(url) as conn:
        runs = PostgresAiRuns(conn)
        assert runs.interrupt_stale(WEEK, NOW - timedelta(minutes=15), NOW) == 1
        assert runs.start(a_run()) is not None
        assert runs.interrupt_stale(WEEK, NOW - timedelta(minutes=15), NOW) == 0

    assert admin(url, "SELECT outcome, failure_reason FROM ai_runs WHERE id = %s", (old,)) == [
        ("failed", "interrupted")
    ]


def test_a_week_starts_on_monday_in_the_database_too(url):
    with pytest.raises(errors.CheckViolation):
        started(url, week=date(2026, 12, 22))


def test_every_column_of_the_run_is_recorded(url):
    run_id = started(url)
    with unit(url) as conn:
        PostgresAiRuns(conn).finish(run_id, FAILED)

    assert admin(
        url,
        "SELECT agent, instructions_version, requested_model, model, input, output, outcome, "
        "failure_reason, failure_detail, started_by, started_at, finished_at FROM ai_runs",
    ) == [
        (
            "weekly_report_writer",
            "weekly-report/1",
            "claude-opus-5-6",
            None,
            {"a": 1},
            None,
            "failed",
            "timeout",
            "APITimeoutError",
            "demo-user",
            datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc),
        )
    ]
