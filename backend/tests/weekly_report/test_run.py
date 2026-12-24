"""The weekly job (RGB-42): one study per run, idempotent, and its exit code says what happened."""

from unittest.mock import create_autospec

import pytest

from backend.app.study.domain.context import Role
from backend.app.weekly_report import run
from backend.app.weekly_report.application.generate_weekly_report import GenerateWeeklyReport
from backend.app.weekly_report.domain.errors import (
    AiNotConfigured,
    AiUnavailable,
    DraftNotAccepted,
    GenerationInProgress,
    NoActiveProjects,
    ReportAlreadyExists,
    ReportNotDraft,
)

STUDY = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def generate(monkeypatch):
    use_case = create_autospec(GenerateWeeklyReport, spec_set=True, instance=True)
    monkeypatch.setattr(run, "_study_exists", lambda settings, context: True)
    monkeypatch.setattr(run, "_use_case", lambda settings, context: use_case)
    return use_case


def test_it_generates_as_the_job_and_never_replaces_a_draft(generate):
    assert run.main(["--study", STUDY]) == 0

    (call,) = generate.execute.call_args_list
    context = call.args[0]
    assert (context.study_id, context.user_id, context.role) == (
        STUDY,
        "weekly-report-job",
        Role.DIRECTOR,
    )
    assert call.kwargs == {"replace": False}


@pytest.mark.parametrize("error", [ReportAlreadyExists, ReportNotDraft, NoActiveProjects])
def test_nothing_to_do_is_not_a_failure(generate, error):
    generate.execute.side_effect = error()

    assert run.main(["--study", STUDY]) == 0


@pytest.mark.parametrize(
    "error", [AiNotConfigured, AiUnavailable, DraftNotAccepted, GenerationInProgress]
)
def test_a_failure_has_its_own_exit_code_and_names_the_cause(generate, capsys, error):
    generate.execute.side_effect = error()

    assert run.main(["--study", STUDY]) == 1
    assert error.code in capsys.readouterr().err


def test_an_unknown_study_is_refused(generate, monkeypatch):
    monkeypatch.setattr(run, "_study_exists", lambda settings, context: False)

    assert run.main(["--study", STUDY]) == 1
    generate.execute.assert_not_called()


def test_a_malformed_study_is_refused():
    with pytest.raises(SystemExit) as raised:
        run.main(["--study", "not-a-uuid"])

    assert raised.value.code == 2


@pytest.mark.integration
def test_the_job_works_under_rls_and_without_a_key_records_the_failure(schema_url, monkeypatch):
    import psycopg

    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'A (sample)')", (STUDY,))
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, 'PRY-2026-001', 'House (sample)', 4)",
            (STUDY,),
        )
    monkeypatch.setenv("DATABASE_URL", url)

    assert run.main(["--study", STUDY.replace("1", "3")]) == 1
    assert run.main(["--study", STUDY]) == 1

    with psycopg.connect(url) as admin:
        found = admin.execute("SELECT study_id::text, failure_reason FROM ai_runs").fetchall()
    assert found == [(STUDY, "not_configured")]
