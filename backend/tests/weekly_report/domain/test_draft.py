"""The answer of the model is checked against the packet before anything is saved (RGB-42)."""

import json
from datetime import date
from decimal import Decimal

import pytest

from backend.app.weekly_report.domain.draft import (
    MAX_ITEM_CHARS,
    MAX_ITEMS,
    MAX_SUMMARY_CHARS,
    DraftRejected,
    check_draft,
)
from backend.app.weekly_report.domain.packet import Promotion, Section
from backend.tests.weekly_report.support import (
    CODE,
    GOOD_ANSWER,
    OTHER,
    answer,
    facts,
    item,
    late,
    packet,
)


def check(content, sent=None):
    text = content if isinstance(content, str) else json.dumps(content)
    return check_draft(text, sent or packet())


def reason_of(content, sent=None):
    with pytest.raises(DraftRejected) as raised:
        check(content, sent)
    return raised.value.reason


def at_risk(text, project=None):
    return reason_or_none(answer(at_risk=[item(text)]), packet(project or late()))


def reason_or_none(content, sent):
    try:
        check(content, sent)
    except DraftRejected as error:
        return error.reason
    return None


def test_a_faithful_answer_becomes_a_draft():
    draft = check(GOOD_ANSWER)

    assert draft.summary == "Hay 1 proyecto en riesgo."
    assert [(i.project_code, i.text) for i in draft.sections[Section.AT_RISK]] == [
        (CODE, "Semáforo en rojo, con 1,5 semanas de retraso.")
    ]
    assert draft.omitted == ()


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "",
        "[]",
        "null",
        '{"summary": "x"}',
        {**GOOD_ANSWER, "extra": []},
        {**GOOD_ANSWER, "at_risk": "x"},
        {**GOOD_ANSWER, "at_risk": [{"project_code": CODE}]},
        {**GOOD_ANSWER, "at_risk": [{"project_code": CODE, "text": 3}]},
        {**GOOD_ANSWER, "at_risk": [{"project_code": [CODE], "text": "x"}]},
        {**GOOD_ANSWER, "summary": None},
    ],
)
def test_an_answer_with_another_shape_is_rejected(content):
    assert reason_of(content) == "invalid_output"


def test_an_invented_code_is_rejected():
    assert reason_of(answer(at_risk=[item("En rojo.", "PRY-2026-999")])) == "unknown_project"


def test_a_project_in_a_section_its_data_do_not_support_is_rejected():
    assert reason_of(answer(pauses=[item("En pausa.")])) == "wrong_section"


def test_a_project_twice_in_a_section_is_rejected():
    twice = answer(at_risk=[item("En rojo."), item("Va con retraso.")])

    assert reason_of(twice) == "duplicated_project"


@pytest.mark.parametrize("text", ["", "   ", "x" * (MAX_ITEM_CHARS + 1), "a\x00b", "a\ud800"])
def test_texts_are_bounded_and_storable(text):
    assert reason_of(answer(at_risk=[item(text)])) == "invalid_text"


@pytest.mark.parametrize("summary", ["", "   ", "x" * (MAX_SUMMARY_CHARS + 1), "a\x00b"])
def test_the_summary_is_bounded_and_storable(summary):
    assert reason_of(answer(summary=summary)) == "invalid_text"


def test_the_number_of_items_is_bounded_to_one_page():
    codes = [f"PRY-2026-{n:03d}" for n in range(1, MAX_ITEMS + 2)]
    sent = packet(*(late(code) for code in codes))

    content = answer("Varios proyectos en riesgo.", at_risk=[item("En rojo.", c) for c in codes])

    assert reason_of(content, sent) == "too_long"


@pytest.mark.parametrize(
    "text",
    [
        "Acumula 1,5 semanas de retraso y sigue en rojo.",
        "Acumula 1.5 semanas de retraso.",
        "PRY-2026-001 va con retraso; próximo hito el 15/01/2027.",
        "Próximo hito el 15 de enero de 2027.",
        "Próximo hito el 15 de enero.",
        "Próximo hito en enero de 2027.",
        "Próximo hito el 2027-01-15.",
        "Próximo hito el viernes 15/1.",
        "Está en la fase 4 y falta: aprobación del entregable, para pasar a la fase 5.",
        "Una situación que conviene revisar.",
    ],
)
def test_claims_present_in_the_data_are_accepted(text):
    assert at_risk(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Acumula 2 semanas de retraso.",
        "Acumula dos semanas de retraso.",
        "Acumula una semana de retraso.",
        "Acumula semana y media de retraso.",
        "Lleva 10 días parado.",
        "Va al 80 % del plan.",
        "Va al ochenta por ciento del plan.",
        "Próximo hito el 16/01/2027.",
        "Próximo hito el 15/01/2028.",
        "Próximo hito el 15 de febrero.",
        "Próximo hito en marzo.",
        "Próximo hito el lunes.",
        "Próximo hito el 31/02/2027.",
        "Está en la fase 6.",
        "Tiene 3 riesgos altos.",
        "Tiene 4 riesgos altos.",
        "Tiene ٣ riesgos.",
        "Lleva 1½ semanas.",
        "Lleva 1.500 semanas.",
        "Depende de PRY-2026-002.",
        "El semáforo está en verde.",
        "El semáforo está en ámbar.",
        "Presupuesto de 1,5 millones.",
    ],
)
def test_a_figure_date_or_light_that_is_not_in_the_data_is_rejected(text):
    assert at_risk(text) == "unsupported_claim"


def test_a_figure_of_another_datum_does_not_vouch_for_this_one():
    project = late(open_issues=3)

    assert at_risk("Tiene 3 problemas abiertos.", project) is None
    assert at_risk("Acumula 3 semanas de retraso.", project) == "unsupported_claim"


def test_an_absent_datum_cannot_be_filled_in():
    project = facts(traffic_light=None, delay_weeks=None, next_milestone_on=None, open_high_risks=1)

    assert at_risk("Semáforo no disponible y 1 riesgo alto.", project) is None
    assert at_risk("En rojo, con 1 riesgo alto.", project) == "unsupported_claim"
    assert at_risk("Tiene 2 semanas de retraso.", project) == "unsupported_claim"
    assert at_risk("Próximo hito el 15/01/2027.", project) == "unsupported_claim"


def test_data_of_another_project_do_not_count():
    sent = packet(late(), late(OTHER, delay_weeks=Decimal("4.0")))
    content = answer("Hay 2 proyectos en riesgo.", at_risk=[item("Acumula 4 semanas.")])

    assert reason_of(content, sent) == "unsupported_claim"


@pytest.mark.parametrize(
    ("summary", "accepted"),
    [
        ("Semana del 21/12/2026: 1 proyecto en riesgo.", True),
        ("Semana del 21 de diciembre: un proyecto en riesgo.", True),
        ("PRY-2026-001 sigue en rojo.", True),
        ("Hay 7 proyectos en riesgo.", False),
        ("Hay siete proyectos en riesgo.", False),
        ("PRY-2026-001 lleva 1,5 semanas de retraso.", False),
        ("PRY-2026-777 sigue en rojo.", False),
    ],
)
def test_the_summary_only_uses_the_totals(summary, accepted):
    content = answer(summary, at_risk=GOOD_ANSWER["at_risk"])

    assert (reason_or_none(content, packet()) is None) is accepted


def test_what_the_model_leaves_out_is_listed_by_the_server():
    sent = packet(late(), facts(OTHER, promotion=Promotion("ready", 5, ())))

    draft = check(GOOD_ANSWER, sent)

    assert draft.omitted == ((Section.UPCOMING_PROMOTIONS, OTHER),)


def test_the_unavailable_data_section_does_not_depend_on_the_model():
    sent = packet(late(next_milestone_on=None))

    draft = check(answer("Sin novedades."), sent)

    assert [(u.project_code, u.fields, u.text) for u in draft.unavailable] == [
        (CODE, ("fecha del próximo hito",), "No disponible: fecha del próximo hito.")
    ]


def test_the_date_of_a_pause_counts_as_data():
    paused = facts(paused=True, expected_resumption=date(2027, 1, 11))
    content = answer("Hay 1 pausa.", pauses=[item("En pausa hasta el 11/01/2027.")])

    assert reason_or_none(content, packet(paused)) is None


def test_the_rejection_detail_is_bounded():
    with pytest.raises(DraftRejected) as raised:
        check(answer(at_risk=[item("9" * MAX_ITEM_CHARS)]))

    assert len(raised.value.detail) <= 300


def in_summary(text, *projects):
    sent = packet(*(projects or (late(), late(OTHER))))
    return reason_or_none(answer(text), sent)


PAUSED = {"paused": True, "expected_resumption": None}


@pytest.mark.parametrize(
    "text",
    [
        "Ha sido una semana tranquila.",
        "Es una semana con retrasos.",
        "Esta ha sido una semana muy intensa.",
        "Semana del 21/12/2026: ha sido una semana normal.",
    ],
)
def test_an_article_that_describes_the_week_is_not_a_figure(text):
    assert in_summary(text) is None


@pytest.mark.parametrize(
    ("text", "changes"),
    [
        ("Es un proyecto con 2 riesgos altos abiertos.", {"open_high_risks": 2}),
        ("Hay un hito el 15/01/2027.", {}),
        ("Hay un hito previsto para el 15 de enero.", {}),
        (
            "Está lista para pasar a una fase nueva, la fase 4.",
            {"phase": 3, "promotion": Promotion("ready", 4, ())},
        ),
        ("Sigue en una pausa sin fecha de reanudación: no disponible.", PAUSED),
        ("Acumula una semana de retraso.", {"delay_weeks": Decimal("1.0")}),
        ("Tiene un riesgo alto abierto.", {"open_high_risks": 1}),
        ("Tiene un problema abierto.", {"open_issues": 1}),
        ("Hay un compromiso incumplido.", {"missed_commitments": 1}),
    ],
)
def test_an_article_that_describes_or_matches_the_data_of_the_project_is_accepted(text, changes):
    assert at_risk(text, late(**changes)) is None


@pytest.mark.parametrize(
    ("text", "changes"),
    [
        ("Acumula una semana de retraso.", {}),
        ("Acumula una semana de retraso.", {"delay_weeks": None}),
        ("Lleva una semana sin avanzar.", {}),
        ("Es una semana con retraso.", {}),
        ("Lleva un mes de retraso.", {}),
        ("Falta un día.", {}),
        ("Lleva un año.", {}),
        ("Tiene un riesgo alto.", {"open_high_risks": 2}),
        ("Tiene un problema.", {"open_issues": 0}),
        ("Es un problema con 2 riesgos.", {"open_high_risks": 2}),
        ("Hay un compromiso incumplido.", {"missed_commitments": 3}),
        ("Hay un hito.", {}),
        ("Hay un hito el 16/01/2027.", {}),
        ("Hay un hito el 15/01/2027.", {"next_milestone_on": None}),
        ("Le falta una fase.", {}),
        ("Está en una pausa.", {}),
        ("Ha tenido una pausa.", PAUSED),
        ("Lleva 1 semana de retraso.", {}),
        ("Lleva 1 pausa.", PAUSED),
        ("Es 1 proyecto.", {}),
    ],
)
def test_an_article_that_states_an_unsupported_quantity_is_rejected(text, changes):
    assert at_risk(text, late(**changes)) == "unsupported_claim"


@pytest.mark.parametrize(
    "text",
    [
        "Hay una semana de retraso.",
        "Es una semana de retraso.",
        "El retraso es una semana con respecto al plan.",
        "Se acumula una semana sin avances.",
        "Hay un proyecto en riesgo.",
        "Es un proyecto en riesgo.",
        "Ha sido 1 semana tranquila.",
        "Hay tres proyectos en riesgo.",
    ],
)
def test_an_article_that_states_a_quantity_in_the_summary_needs_a_total(text):
    # Two projects, both at risk: no total is 1 (nor 3).
    assert in_summary(text) == "unsupported_claim"
