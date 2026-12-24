"""Generating the draft (RGB-42): permission, one draft per week, and a record of every run."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.study.domain.context import Role
from backend.app.weekly_report.application.gather_packet import GatherPacket
from backend.app.weekly_report.application.generate_weekly_report import (
    STALE_AFTER,
    GenerateWeeklyReport,
    ReportStore,
)
from backend.app.weekly_report.application.instructions import (
    INSTRUCTIONS,
    INSTRUCTIONS_VERSION,
)
from backend.app.weekly_report.domain.errors import (
    AiNotConfigured,
    AiUnavailable,
    DraftNotAccepted,
    GenerationInProgress,
    NoActiveProjects,
    ReportAlreadyExists,
    ReportNotDraft,
)
from backend.app.weekly_report.domain.ports import (
    AiRuns,
    DraftWriter,
    WeeklyReports,
    WriterFailure,
)
from backend.app.weekly_report.domain.report import NewRun, WeeklyReport
from backend.tests.weekly_report.support import (
    CODE,
    NOW,
    TODAY,
    WEEK,
    a_context,
    answer,
    item,
    late,
    packet,
    reply,
)


def a_report(**changes):
    base = WeeklyReport(
        week_start=WEEK,
        status="draft",
        version=1,
        content={},
        run_id="run-1",
        generated_at=NOW,
        instructions_version=INSTRUCTIONS_VERSION,
        model="claude-opus-5-6",
    )
    return replace(base, **changes)


class Scene:
    """The use case over simulated ports, recording which units are open during the call."""

    def __init__(self):
        self.reports = create_autospec(WeeklyReports, spec_set=True, instance=True)
        self.runs = create_autospec(AiRuns, spec_set=True, instance=True)
        self.audit = create_autospec(AuditLog, spec_set=True, instance=True)
        self.gather = create_autospec(GatherPacket, spec_set=True, instance=True)
        self.writer = create_autospec(DraftWriter, spec_set=True, instance=True)
        self.open_units = 0
        self.open_units_during_the_call = None
        self.reports.get.return_value = None
        self.reports.save_draft.return_value = a_report()
        self.runs.start.return_value = "run-1"
        self.runs.finish.return_value = True
        self.gather.execute.return_value = packet(late())
        self.writer.model = "claude-opus-5-6"
        self.answers(reply())

    def answers(self, outcome):
        def write(instructions, payload):
            self.open_units_during_the_call = self.open_units
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        self.writer.write.side_effect = write

    @contextmanager
    def _unit(self, value):
        self.open_units += 1
        try:
            yield value
        finally:
            self.open_units -= 1

    def run(self, role=Role.PARTNER, replace=False):
        return GenerateWeeklyReport(
            lambda: self._unit(self.gather),
            lambda: self._unit(ReportStore(self.reports, self.runs, self.audit)),
            self.writer,
            lambda: NOW,
        ).execute(a_context(role), replace=replace)

    @property
    def result(self):
        (call,) = self.runs.finish.call_args_list
        return call.args[1]

    @property
    def events(self):
        return [call.args[0] for call in self.audit.record.call_args_list]


@pytest.fixture
def scene():
    return Scene()


def test_it_saves_the_checked_draft_of_the_current_week(scene):
    report = scene.run()

    assert report == a_report()
    scene.gather.execute.assert_called_once_with(WEEK, TODAY)
    scene.writer.write.assert_called_once_with(INSTRUCTIONS, packet(late()).to_payload())
    week, content, run_id, generated_at = scene.reports.save_draft.call_args.args
    assert (week, run_id, generated_at) == (WEEK, "run-1", NOW)
    assert content == {
        "summary": "Hay 1 proyecto en riesgo.",
        "sections": {
            "at_risk": [
                {"project_code": CODE, "text": "Semáforo en rojo, con 1,5 semanas de retraso."}
            ],
            "upcoming_promotions": [],
            "blockers": [],
            "pauses": [],
        },
        "unavailable": [],
        "omitted": [],
    }


def test_an_absent_datum_is_saved_as_no_disponible_even_if_the_model_says_nothing(scene):
    scene.gather.execute.return_value = packet(late(next_milestone_on=None))

    scene.run()

    content = scene.reports.save_draft.call_args.args[1]
    assert content["unavailable"] == [
        {
            "project_code": CODE,
            "fields": ["fecha del próximo hito"],
            "text": "No disponible: fecha del próximo hito.",
        }
    ]


def test_no_transaction_stays_open_during_the_call(scene):
    scene.run()

    assert scene.open_units_during_the_call == 0


def test_a_successful_run_records_agent_version_input_and_output(scene):
    scene.run()

    scene.runs.start.assert_called_once_with(
        NewRun(
            week_start=WEEK,
            instructions_version=INSTRUCTIONS_VERSION,
            requested_model="claude-opus-5-6",
            input=packet(late()).to_payload(),
            started_by="demo-user",
            started_at=NOW,
        )
    )
    result = scene.result
    assert result.output == reply().text
    assert (result.model, result.input_tokens, result.output_tokens) == (
        "claude-opus-5-6",
        900,
        300,
    )
    assert result.failure_reason is None


def test_the_generation_is_audited(scene):
    scene.run()

    (event,) = scene.events
    assert (event.entity, event.entity_id, event.action, event.version, event.outcome) == (
        "weekly_report",
        "2026-12-21",
        "generate",
        1,
        Outcome.OK,
    )
    assert event.new_value == {
        "run_id": "run-1",
        "instructions_version": INSTRUCTIONS_VERSION,
        "model": "claude-opus-5-6",
    }


@pytest.mark.parametrize("role", [r for r in Role if r not in (Role.PARTNER, Role.DIRECTOR)])
def test_other_roles_are_refused_before_reading_anything_and_audited(scene, role):
    with pytest.raises(NotPermitted):
        scene.run(role)

    scene.gather.execute.assert_not_called()
    scene.writer.write.assert_not_called()
    (event,) = scene.events
    assert (event.outcome, event.new_value) == (Outcome.REJECTED, {"error": "no_authority"})


def test_an_existing_draft_is_not_overwritten_unless_asked(scene):
    scene.reports.get.return_value = a_report()

    with pytest.raises(ReportAlreadyExists):
        scene.run()

    scene.writer.write.assert_not_called()
    assert scene.events[0].new_value == {"error": "report_already_exists"}


def test_an_existing_draft_is_replaced_on_request(scene):
    scene.reports.get.return_value = a_report()
    scene.reports.save_draft.return_value = a_report(version=2)

    assert scene.run(replace=True).version == 2
    assert (scene.events[0].action, scene.events[0].version) == ("regenerate", 2)


@pytest.mark.parametrize("replace_it", [True, False])
def test_a_report_that_is_no_longer_a_draft_is_never_replaced(scene, replace_it):
    scene.reports.get.return_value = a_report(status="reviewed")

    with pytest.raises(ReportNotDraft):
        scene.run(replace=replace_it)

    scene.writer.write.assert_not_called()


def test_a_draft_reviewed_during_the_call_is_kept_and_the_run_fails(scene):
    scene.reports.get.side_effect = [a_report(), a_report(), a_report(status="reviewed")]

    with pytest.raises(ReportNotDraft):
        scene.run(replace=True)

    scene.reports.save_draft.assert_not_called()
    assert scene.result.failure_reason == "report_not_draft"


def test_a_draft_saved_between_the_check_and_the_start_is_not_paid_twice(scene):
    scene.reports.get.side_effect = [None, a_report()]

    with pytest.raises(ReportAlreadyExists):
        scene.run()

    scene.writer.write.assert_not_called()


def test_a_second_generation_at_the_same_time_is_refused(scene):
    scene.runs.start.return_value = None

    with pytest.raises(GenerationInProgress):
        scene.run()

    scene.writer.write.assert_not_called()
    assert scene.events[0].new_value == {"error": "generation_in_progress"}


def test_runs_whose_process_died_are_closed_first(scene):
    scene.run()

    scene.runs.interrupt_stale.assert_called_once_with(WEEK, NOW - STALE_AFTER, NOW)
    assert STALE_AFTER > timedelta(minutes=5)


def test_a_run_closed_by_someone_else_saves_nothing(scene):
    scene.runs.finish.return_value = False

    with pytest.raises(GenerationInProgress):
        scene.run()

    scene.reports.save_draft.assert_not_called()


def test_without_active_projects_there_is_nothing_to_ask(scene):
    scene.gather.execute.side_effect = NoActiveProjects()

    with pytest.raises(NoActiveProjects):
        scene.run()

    scene.writer.write.assert_not_called()
    assert scene.events[0].new_value == {"error": "no_active_projects"}


@pytest.mark.parametrize(
    ("reason", "error"),
    [
        ("not_configured", AiNotConfigured),
        ("timeout", AiUnavailable),
        ("connection", AiUnavailable),
        ("rate_limited", AiUnavailable),
        ("provider_error", AiUnavailable),
        ("request_rejected", AiUnavailable),
        ("refusal", DraftNotAccepted),
        ("max_tokens", DraftNotAccepted),
        ("schema_enforcement_failed", DraftNotAccepted),
        ("unexpected_stop", DraftNotAccepted),
    ],
)
def test_every_failure_of_the_model_is_recorded_and_saves_no_draft(scene, reason, error):
    partial = reply(model="claude-opus-5-5")
    scene.answers(WriterFailure(reason, "internal detail", partial))

    with pytest.raises(error) as raised:
        scene.run()

    scene.reports.save_draft.assert_not_called()
    result = scene.result
    assert (result.failure_reason, result.failure_detail) == (reason, "internal detail")
    assert (result.output, result.model) == (partial.text, "claude-opus-5-5")
    assert "internal" not in raised.value.message
    (event,) = scene.events
    assert (event.outcome, event.new_value) == (
        Outcome.REJECTED,
        {"error": reason, "run_id": "run-1"},
    )


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (answer(at_risk=[item("En rojo.", "PRY-2026-999")]), "unknown_project"),
        (answer(at_risk=[item("Lleva 9 semanas de retraso.")]), "unsupported_claim"),
        (answer(pauses=[item("En pausa.")]), "wrong_section"),
    ],
)
def test_an_answer_that_does_not_match_the_data_is_recorded_as_failed(scene, content, reason):
    scene.answers(reply(content))

    with pytest.raises(DraftNotAccepted):
        scene.run()

    scene.reports.save_draft.assert_not_called()
    assert scene.result.failure_reason == reason
    assert scene.result.output == reply(content).text


def test_an_unexpected_error_closes_the_run_and_is_not_hidden(scene):
    scene.answers(RuntimeError("boom with a secret"))

    with pytest.raises(RuntimeError):
        scene.run()

    assert scene.result.failure_reason == "unexpected_error"
    assert scene.result.failure_detail == "RuntimeError"


def test_the_output_is_recorded_without_characters_the_database_cannot_hold(scene):
    scene.answers(reply(text="bad \x00 \ud800"))

    with pytest.raises(DraftNotAccepted):
        scene.run()

    assert scene.result.output == "bad  ?"
