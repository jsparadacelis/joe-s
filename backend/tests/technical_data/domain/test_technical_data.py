"""The whole sheet of a project: complete by the catalog, with the bulk operations."""

import pytest

from backend.app.technical_data.domain.catalog import CATALOG, Source
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.app.technical_data.domain.errors import EmptyDatum, UnknownDatum
from backend.app.technical_data.domain.technical_data import TechnicalData


def a_queried_row(field_id, original, **overrides):
    values = {
        "field_id": field_id,
        "value": original,
        "source": Source.CATASTRO,
        "original": original,
        "verified": False,
    }
    values.update(overrides)
    return TechnicalDatum(**values)


def a_sheet(*rows):
    return TechnicalData.from_rows(rows)


def test_an_empty_sheet_has_every_datum_of_the_catalog_in_order_and_blank():
    sheet = TechnicalData.from_rows([])

    assert [d.field_id for d in sheet.data] == [d.id for d in CATALOG]
    assert all(d.value == "" and d.original is None and not d.verified for d in sheet.data)
    assert [d.source for d in sheet.data] == [d.source for d in CATALOG]


def test_stored_rows_replace_the_blanks_and_the_order_stays_the_catalogs():
    sheet = a_sheet(a_queried_row("year", "1958"), a_queried_row("address", "CL EJEMPLO 1"))

    assert sheet.get("year").value == "1958"
    assert sheet.get("address").value == "CL EJEMPLO 1"
    assert [d.field_id for d in sheet.data] == [d.id for d in CATALOG]


def test_a_stored_row_of_an_unknown_datum_is_rejected():
    with pytest.raises(UnknownDatum):
        a_sheet(a_queried_row("owner", "x"))


def test_getting_an_unknown_datum_is_rejected():
    with pytest.raises(UnknownDatum):
        a_sheet().get("owner")


def test_editing_returns_a_new_sheet_and_leaves_the_old_one_alone():
    sheet = a_sheet(a_queried_row("builtArea", "142"))

    edited = sheet.edit("builtArea", "138")

    assert edited.get("builtArea").value == "138"
    assert sheet.get("builtArea").value == "142"


def test_restoring_goes_back_to_the_original():
    sheet = a_sheet(a_queried_row("builtArea", "142", value="138"))

    assert sheet.restore("builtArea").get("builtArea").value == "142"


def test_verifying_one_datum_leaves_the_others_pending():
    sheet = a_sheet(a_queried_row("builtArea", "142"), a_queried_row("year", "1958"))

    verified = sheet.verify("year")

    assert verified.get("year").verified is True
    assert verified.get("builtArea").verified is False


def test_verifying_an_empty_datum_is_rejected():
    with pytest.raises(EmptyDatum):
        a_sheet().verify("maxHeight")


def test_verify_all_verifies_every_datum_with_a_value_and_skips_the_blank_ones():
    sheet = a_sheet(a_queried_row("builtArea", "142"), a_queried_row("year", "1958"))

    verified = sheet.verify_all()

    assert {d.field_id for d in verified.data if d.verified} == {"builtArea", "year"}
    assert verified.get("maxHeight").verified is False


def test_changes_since_lists_only_the_data_that_differ():
    before = a_sheet(a_queried_row("builtArea", "142"), a_queried_row("year", "1958"))

    after = before.edit("builtArea", "138")

    assert [d.field_id for d in after.changes_since(before)] == ["builtArea"]
    assert after.changes_since(after) == ()


class TestRefresh:
    def test_the_queried_values_fill_the_blank_data(self):
        outcome = a_sheet().refresh({"address": "CL EJEMPLO 1", "year": "1958"})

        assert outcome.sheet.get("address").value == "CL EJEMPLO 1"
        assert outcome.sheet.get("year").original == "1958"
        assert outcome.not_applied == ()

    def test_edited_and_verified_data_keep_the_persons_value(self):
        sheet = a_sheet(a_queried_row("builtArea", "142", value="138", verified=True))

        refreshed = sheet.refresh({"builtArea": "150"}).sheet.get("builtArea")

        assert (refreshed.value, refreshed.original, refreshed.verified) == ("138", "150", True)

    def test_the_manual_planning_data_are_never_touched(self):
        planning = TechnicalDatum(
            field_id="maxHeight", value="10,5", source=Source.MANUAL, verified=True
        )
        sheet = a_sheet(planning)

        outcome = sheet.refresh({"maxHeight": "99", "year": "1958"})

        assert outcome.sheet.get("maxHeight") == planning
        assert outcome.not_applied == ("maxHeight",)

    def test_data_the_query_does_not_return_are_left_as_they_are(self):
        sheet = a_sheet(
            a_queried_row("altitude", "490", value="500", verified=True),
            a_queried_row("year", "1958", verified=True),
        )

        outcome = sheet.refresh({"year": "1960"})

        assert outcome.sheet.get("altitude") == sheet.get("altitude")
        assert outcome.sheet.get("year").value == "1960"

    def test_a_value_that_does_not_fit_its_field_is_not_written_and_is_reported(self):
        sheet = a_sheet(a_queried_row("use", "Residencial", verified=True))

        outcome = sheet.refresh({"use": "Mixed use", "year": "1958"})

        assert outcome.sheet.get("use") == sheet.get("use")
        assert outcome.sheet.get("year").value == "1958"
        assert outcome.not_applied == ("use",)

    def test_an_unknown_datum_in_the_query_is_rejected(self):
        with pytest.raises(UnknownDatum):
            a_sheet().refresh({"owner": "x"})

    def test_refreshing_with_an_empty_query_changes_nothing(self):
        sheet = a_sheet(a_queried_row("year", "1958"))

        outcome = sheet.refresh({})

        assert outcome.sheet == sheet


def a_slope_sheet(slope="12", slope_type="Moderada (10–20 %)", **slope_type_overrides):
    """Slope and its type as the terrain query left them (both calculated)."""
    return a_sheet(
        a_queried_row("slope", slope, source=Source.CALCULATED),
        a_queried_row("slopeType", slope_type, source=Source.CALCULATED, **slope_type_overrides),
    )


def a_hand_typed_slope_type_sheet():
    return a_sheet(
        a_queried_row("slope", "12", source=Source.CALCULATED),
        TechnicalDatum(field_id="slopeType", value="Llana (< 3 %)", source=Source.MANUAL),
    )


class TestSlopeType:
    """E5 · RGB-28: the slope type follows the slope unless a person chose it."""

    def test_editing_the_slope_recalculates_its_type(self):
        sheet = a_slope_sheet(verified=True)

        edited = sheet.edit("slope", "5")

        slope_type = edited.get("slopeType")
        assert slope_type.value == "Suave (3–10 %)"
        assert slope_type.original == "Suave (3–10 %)"
        assert slope_type.source is Source.CALCULATED
        assert not slope_type.verified

    def test_restoring_the_slope_recalculates_its_type_from_the_original(self):
        sheet = a_slope_sheet().edit("slope", "5")

        restored = sheet.restore("slope")

        assert restored.get("slope").value == "12"
        assert restored.get("slopeType").value == "Moderada (10–20 %)"
        assert not restored.get("slopeType").edited

    @pytest.mark.parametrize(
        ("slope", "expected"),
        [
            ("2,9", "Llana (< 3 %)"),
            ("3", "Suave (3–10 %)"),
            ("35", "Pronunciada (20–35 %)"),
            ("35,1", "Muy pronunciada (> 35 %)"),
        ],
    )
    def test_the_limits_of_the_categories_are_the_terrain_rule(self, slope, expected):
        assert a_slope_sheet().edit("slope", slope).get("slopeType").value == expected

    def test_an_edited_slope_type_is_kept(self):
        sheet = a_slope_sheet().edit("slopeType", "Pronunciada (20–35 %)")

        edited = sheet.edit("slope", "5")

        assert edited.get("slopeType") == sheet.get("slopeType")

    def test_a_slope_type_typed_in_by_hand_is_kept(self):
        sheet = a_hand_typed_slope_type_sheet()

        edited = sheet.edit("slope", "5")

        assert edited.get("slopeType") == sheet.get("slopeType")

    def test_a_slope_typed_in_by_hand_fills_a_blank_type(self):
        edited = a_sheet().edit("slope", "25")

        assert edited.get("slopeType").value == "Pronunciada (20–35 %)"

    def test_the_same_slope_changes_nothing(self):
        sheet = a_slope_sheet(slope_type="Suave (3–10 %)", verified=True)

        edited = sheet.edit("slope", "12")

        assert edited.get("slopeType") == sheet.get("slopeType")

    def test_editing_another_datum_does_not_touch_the_type(self):
        sheet = a_slope_sheet(slope_type="Suave (3–10 %)")

        edited = sheet.edit("altitude", "40")

        assert edited.get("slopeType") == sheet.get("slopeType")

    def test_a_refresh_derives_the_type_from_the_slope_the_person_kept(self):
        sheet = a_slope_sheet().edit("slope", "5")

        outcome = sheet.refresh({"slope": "12", "slopeType": "Moderada (10–20 %)"})

        assert outcome.sheet.get("slope").value == "5"
        assert outcome.sheet.get("slopeType").value == "Suave (3–10 %)"

    def test_a_refresh_keeps_an_edited_type(self):
        sheet = a_slope_sheet().edit("slopeType", "Llana (< 3 %)")

        outcome = sheet.refresh({"slope": "30", "slopeType": "Pronunciada (20–35 %)"})

        assert outcome.sheet.get("slopeType").value == "Llana (< 3 %)"

    def test_a_refresh_without_terrain_leaves_a_manual_type_alone(self):
        sheet = a_hand_typed_slope_type_sheet()

        outcome = sheet.refresh({"address": "CL EJEMPLO 1"})

        assert outcome.sheet.get("slopeType") == sheet.get("slopeType")
