"""Export cells: how a database value becomes a JSON value and a CSV cell (RGB-44)."""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from backend.app.export.domain.cells import csv_cell, json_value

UTC = timezone.utc
THE_ID = UUID("11111111-1111-1111-1111-111111111111")


class TestJsonValue:
    def test_scalars_pass_through(self):
        assert [json_value(v) for v in (None, True, 3, 2.5, "text")] == [None, True, 3, 2.5, "text"]

    def test_a_uuid_is_text(self):
        assert json_value(THE_ID) == "11111111-1111-1111-1111-111111111111"

    def test_a_date_is_iso(self):
        assert json_value(date(2026, 12, 23)) == "2026-12-23"

    def test_an_instant_is_shown_in_madrid_with_its_offset(self):
        assert json_value(datetime(2026, 7, 1, 12, 0, tzinfo=UTC)) == "2026-07-01T14:00:00+02:00"
        assert json_value(datetime(2026, 12, 1, 12, 0, tzinfo=UTC)) == "2026-12-01T13:00:00+01:00"

    def test_an_instant_in_another_zone_keeps_being_the_same_instant(self):
        moment = datetime(2026, 7, 1, 12, 0, tzinfo=timezone(timedelta(hours=-5)))

        assert json_value(moment) == "2026-07-01T19:00:00+02:00"

    def test_a_naive_instant_is_taken_as_utc(self):
        assert json_value(datetime(2026, 12, 1, 12, 0)) == "2026-12-01T13:00:00+01:00"

    def test_a_decimal_is_text_so_no_precision_is_lost(self):
        assert json_value(Decimal("1234567.50")) == "1234567.50"

    def test_nested_values_are_converted_and_tuples_become_lists(self):
        value = {"id": THE_ID, "days": (date(2026, 1, 2),), "n": [Decimal("1.5")]}

        assert json_value(value) == {"id": str(THE_ID), "days": ["2026-01-02"], "n": ["1.5"]}

    def test_the_result_is_serializable(self):
        json.dumps(json_value({"a": [THE_ID, Decimal("1"), date(2026, 1, 1)]}))


class TestCsvCell:
    def test_none_is_empty(self):
        assert csv_cell(None) == ""

    def test_booleans_are_lowercase_words(self):
        assert (csv_cell(True), csv_cell(False)) == ("true", "false")

    def test_plain_text_is_unchanged(self):
        assert csv_cell("Vivienda unifamiliar (sample)") == "Vivienda unifamiliar (sample)"

    @pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
    def test_text_that_would_be_a_formula_gets_a_quote_in_front(self, start):
        assert csv_cell(f"{start}1+1") == f"'{start}1+1"

    def test_a_dash_inside_the_text_is_not_touched(self):
        assert csv_cell("PRY-2026-001") == "PRY-2026-001"

    def test_negative_real_numbers_are_not_altered(self):
        assert csv_cell(-5) == "-5"
        assert csv_cell(Decimal("-5.50")) == "-5.50"
        assert csv_cell(-0.25) == "-0.25"

    def test_text_that_looks_like_a_negative_number_is_still_text_and_is_neutralised(self):
        assert csv_cell("-5") == "'-5"

    def test_dates_are_iso(self):
        assert csv_cell(date(2026, 12, 23)) == "2026-12-23"
        assert csv_cell(datetime(2026, 12, 1, 12, 0, tzinfo=UTC)) == "2026-12-01T13:00:00+01:00"

    def test_a_uuid_is_text(self):
        assert csv_cell(THE_ID) == str(THE_ID)

    def test_nested_json_is_json_text_with_accents_kept(self):
        cell = csv_cell({"nota": "ñandú =x", "n": [1, 2]})

        assert json.loads(cell) == {"nota": "ñandú =x", "n": [1, 2]}
        assert "ñandú" in cell

    def test_an_array_is_json_text(self):
        assert csv_cell([1, 2, 3]) == "[1, 2, 3]"

    def test_a_text_array_of_formulas_is_json_text_and_cannot_start_a_formula(self):
        assert csv_cell(["=1+1"]).startswith("[")

    def test_an_empty_array_is_json_text_and_not_blank(self):
        assert csv_cell([]) == "[]"
