"""RGB-11 (B): the next milestone of a project, a name and a due date, validated in the domain.

Contract:
- NextMilestone.from_input(name, due_on) -> NextMilestone(name: str, due_on: date); the name is
  trimmed, required, at most 200 characters and storable; the date is required, `YYYY-MM-DD`
  and real. A past date is accepted: the milestone is simply overdue.
- Errors are `MilestoneFieldError` with `field` ("name" or "due_on"), `code` ("required_field"
  or "invalid_field") and a Spanish message; `details()` carries the field. Name is checked first.
"""

from datetime import date

import pytest

from backend.app.lifecycle.domain.errors import MilestoneFieldError
from backend.app.lifecycle.domain.next_milestone import MAX_NAME_LENGTH, NextMilestone


class TestValid:
    def test_keeps_the_trimmed_name_and_parses_the_date(self):
        milestone = NextMilestone.from_input("  Basic design delivery (sample) ", "2026-12-10")

        assert milestone == NextMilestone("Basic design delivery (sample)", date(2026, 12, 10))

    def test_a_past_date_is_accepted_as_overdue(self):
        assert NextMilestone.from_input("Review", "2020-01-01").due_on == date(2020, 1, 1)

    def test_the_date_is_trimmed_too(self):
        assert NextMilestone.from_input("Review", " 2026-12-10 ").due_on == date(2026, 12, 10)

    def test_a_name_of_the_maximum_length_is_accepted(self):
        name = "x" * MAX_NAME_LENGTH

        assert NextMilestone.from_input(name, "2026-12-10").name == name

    def test_the_maximum_length_is_200(self):
        assert MAX_NAME_LENGTH == 200


def error_of(name, due_on):
    with pytest.raises(MilestoneFieldError) as caught:
        NextMilestone.from_input(name, due_on)
    error = caught.value
    return error.field, error.code, error.message


class TestName:
    @pytest.mark.parametrize("name", [None, "", "   "])
    def test_is_required(self, name):
        assert error_of(name, "2026-12-10") == (
            "name",
            "required_field",
            "El campo «Nombre» es obligatorio.",
        )

    def test_must_be_text(self):
        assert error_of(12, "2026-12-10") == (
            "name",
            "invalid_field",
            "El campo «Nombre» no es válido: debe ser un texto.",
        )

    def test_is_at_most_200_characters(self):
        assert error_of("x" * 201, "2026-12-10") == (
            "name",
            "invalid_field",
            "El campo «Nombre» no es válido: admite como máximo 200 caracteres.",
        )

    def test_rejects_characters_postgres_cannot_store(self):
        assert error_of("Review\x00", "2026-12-10") == (
            "name",
            "invalid_field",
            "El campo «Nombre» no es válido: contiene caracteres no permitidos.",
        )

    def test_is_checked_before_the_date(self):
        assert error_of("", "not a date")[0] == "name"


class TestDueOn:
    @pytest.mark.parametrize("due_on", [None, "", "  "])
    def test_is_required(self, due_on):
        assert error_of("Review", due_on) == (
            "due_on",
            "required_field",
            "El campo «Fecha» es obligatorio.",
        )

    @pytest.mark.parametrize(
        "due_on", ["10/12/2026", "2026-1-5", "20261210", 20261210, "2026-12-10T00:00"]
    )
    def test_must_be_an_iso_date(self, due_on):
        assert error_of("Review", due_on) == (
            "due_on",
            "invalid_field",
            "El campo «Fecha» no es válido: debe ser una fecha con formato aaaa-mm-dd.",
        )

    @pytest.mark.parametrize("due_on", ["2026-02-30", "2026-13-01"])
    def test_must_exist(self, due_on):
        assert error_of("Review", due_on) == (
            "due_on",
            "invalid_field",
            "El campo «Fecha» no es válido: no es una fecha existente.",
        )


def test_the_error_details_carry_the_field():
    with pytest.raises(MilestoneFieldError) as caught:
        NextMilestone.from_input("Review", "")

    assert caught.value.details() == {"field": "due_on"}
