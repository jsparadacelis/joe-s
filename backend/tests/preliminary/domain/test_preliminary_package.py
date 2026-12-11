"""Preliminary-package rules (pure domain): validation, completeness and permissions.

Names fixed here: backend.app.preliminary.domain.preliminary_package with PRELIMINARY_PHASE (3),
PRELIMINARY_PACKAGE_KEY, EDITABLE_FIELDS, REQUIRED_FIELDS, PACKAGE_FIELD_LABELS, build_package,
validate_package_update, completeness, Completeness, package_permissions, PackagePermissions.
"""

import math

import pytest

from backend.app.preliminary.domain.errors import (
    InvalidPackageField,
    InvalidPackageRequest,
    UnknownPackageField,
)
from backend.app.preliminary.domain.preliminary_package import (
    EDITABLE_FIELDS,
    FROZEN_PACKAGE_VERSION,
    PRELIMINARY_PACKAGE_KEY,
    PRELIMINARY_PHASE,
    REQUIRED_FIELDS,
    build_package,
    completeness,
    package_permissions,
    validate_package_update,
)

FILLED = {
    "alternatives": ["Rehabilitation (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"},
}


class TestFieldsAndDefaults:
    def test_constants(self):
        assert PRELIMINARY_PHASE == 3
        assert PRELIMINARY_PACKAGE_KEY == "preliminary_package"
        assert FROZEN_PACKAGE_VERSION == 1
        assert EDITABLE_FIELDS == (
            "alternatives",
            "target_cost",
            "materiality_links",
            "client_approval",
        )
        assert REQUIRED_FIELDS == EDITABLE_FIELDS

    def test_an_empty_package_has_empty_lists_no_cost_and_no_approval(self):
        package = build_package(None)

        assert package == {
            "alternatives": [],
            "target_cost": None,
            "materiality_links": [],
            "client_approval": None,
        }

    def test_stored_values_are_read_back(self):
        package = build_package(FILLED)

        assert package["alternatives"] == ["Rehabilitation (sample)"]
        assert package["target_cost"] == 250000
        assert package["materiality_links"] == ["https://example.test/anteproyecto"]
        assert package["client_approval"] == {
            "date": "2026-12-01",
            "registered_by": "demo-user",
        }

    def test_blank_stored_texts_are_dropped(self):
        package = build_package({"alternatives": ["  ", "Valid (sample)"]})

        assert package["alternatives"] == ["Valid (sample)"]


class TestValidation:
    def test_valid_values_are_normalized(self):
        update = validate_package_update(
            {
                "alternatives": ["  Rehabilitation (sample)  ", "  "],
                "target_cost": 1200.5,
                "materiality_links": [" https://example.test/a ", ""],
                "client_approval": {"date": "2027-02-28"},
            }
        )

        assert update == {
            "alternatives": ["Rehabilitation (sample)"],
            "target_cost": 1200.5,
            "materiality_links": ["https://example.test/a"],
            "client_approval": {"date": "2027-02-28"},
        }

    def test_null_or_empty_values_clear_the_field(self):
        assert validate_package_update(
            {
                "alternatives": None,
                "materiality_links": [],
                "target_cost": None,
                "client_approval": None,
            }
        ) == {
            "alternatives": [],
            "materiality_links": [],
            "target_cost": None,
            "client_approval": None,
        }

    def test_a_whole_cost_is_stored_as_an_integer(self):
        update = validate_package_update({"target_cost": 1000.0})

        assert update["target_cost"] == 1000
        assert isinstance(update["target_cost"], int)

    @pytest.mark.parametrize("fields", [None, [], "x", 3, {}])
    def test_the_request_must_be_a_non_empty_object(self, fields):
        with pytest.raises(InvalidPackageRequest) as raised:
            validate_package_update(fields)

        assert raised.value.code == "invalid_request"

    @pytest.mark.parametrize("name", ["code", "phase", "completeness", "ALTERNATIVES", ""])
    def test_unknown_fields_are_rejected(self, name):
        with pytest.raises(UnknownPackageField) as raised:
            validate_package_update({name: "x"})

        assert raised.value.code == "unknown_field"
        assert raised.value.field == name

    @pytest.mark.parametrize("value", ["text", 1, True, {"a": 1}, [1]])
    def test_alternatives_must_be_a_list_of_texts(self, value):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"alternatives": value})

        assert raised.value.code == "invalid_field"
        assert raised.value.field == "alternatives"
        assert "Alternativas estudiadas" in raised.value.message

    def test_alternatives_are_limited_in_length_and_count(self):
        assert validate_package_update({"alternatives": ["x" * 500]})["alternatives"] == ["x" * 500]
        with pytest.raises(InvalidPackageField):
            validate_package_update({"alternatives": ["x" * 501]})
        with pytest.raises(InvalidPackageField):
            validate_package_update({"alternatives": [f"Alternative {n}" for n in range(21)]})

    @pytest.mark.parametrize("text", ["a\x00b", "a\ud800b"])
    def test_unstorable_characters_are_rejected(self, text):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"alternatives": [text]})

        assert "caracteres no permitidos" in raised.value.message

    @pytest.mark.parametrize(
        "url",
        [
            "not a url",
            "ftp://example.test/file",
            "javascript:alert(1)",
            "https://",
            "http:///path",
            "//example.test/a",
            "https://example.test/" + "x" * 2000,
            "file:///etc/passwd",
            1,
            True,
        ],
    )
    def test_links_must_be_http_or_https_urls_with_a_host(self, url):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"materiality_links": [url]})

        assert raised.value.field == "materiality_links"
        assert "Materialidad e imágenes" in raised.value.message

    def test_links_are_limited_in_count(self):
        with pytest.raises(InvalidPackageField):
            validate_package_update(
                {"materiality_links": [f"https://example.test/{n}" for n in range(21)]}
            )

    @pytest.mark.parametrize(
        "value", [0, -1, 0.001, 1.234, 1_000_000_001, True, False, "100", [], math.inf, math.nan]
    )
    def test_the_cost_must_be_a_bounded_positive_number_with_two_decimals_at_most(self, value):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"target_cost": value})

        assert raised.value.field == "target_cost"
        assert "Coste objetivo" in raised.value.message

    @pytest.mark.parametrize("value", [0.01, 1, 999_999_999.99, 1_000_000_000])
    def test_the_cost_bounds_are_inclusive(self, value):
        assert validate_package_update({"target_cost": value})["target_cost"] == value

    def test_links_are_trimmed_and_blank_ones_dropped_before_counting(self):
        links = [f"https://example.test/{n}" for n in range(20)] + ["  ", ""]

        assert len(validate_package_update({"materiality_links": links})["materiality_links"]) == 20

    @pytest.mark.parametrize("value", ["2026-12-01", 20261201, True, [], {}])
    def test_the_approval_must_be_an_object_with_a_date(self, value):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"client_approval": value})

        assert raised.value.field == "client_approval"
        assert "Aprobación del cliente" in raised.value.message

    @pytest.mark.parametrize("key", ["registered_by", "date ", "client"])
    def test_the_approval_rejects_unknown_keys(self, key):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"client_approval": {key: "demo-user"}})

        assert raised.value.field == "client_approval"

    @pytest.mark.parametrize("date", ["2026-02-30", "01/12/2026", "1999-12-31", "2101-01-01", ""])
    def test_the_approval_date_must_be_real_and_bounded(self, date):
        with pytest.raises(InvalidPackageField) as raised:
            validate_package_update({"client_approval": {"date": date}})

        assert raised.value.field == "client_approval"


class TestCompleteness:
    def test_a_full_package_is_complete(self):
        found = completeness(build_package(FILLED))

        assert (found.alternatives_studied, found.target_cost_set) == (True, True)
        assert (found.materiality_links_added, found.client_approval_recorded) == (True, True)
        assert found.missing == []
        assert found.complete is True

    def test_an_empty_package_lists_every_requirement_in_display_order(self):
        found = completeness(build_package(None))

        assert found.missing == [
            "Alternativas estudiadas",
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        assert found.complete is False

    @pytest.mark.parametrize(
        ("stored", "missing"),
        [
            ({"alternatives": []}, ["Alternativas estudiadas"]),
            ({"target_cost": None}, ["Coste objetivo"]),
            ({"materiality_links": []}, ["Materialidad e imágenes"]),
            ({"client_approval": None}, ["Aprobación del cliente"]),
        ],
    )
    def test_each_point_is_checked_on_its_own(self, stored, missing):
        found = completeness(build_package({**FILLED, **stored}))

        assert found.missing == missing


class TestPermissions:
    def test_phase_3_editor_and_promoter_with_a_complete_package(self):
        found = completeness(build_package(FILLED))

        permissions = package_permissions(phase=3, editor=True, promoter=True, completeness=found)

        assert (permissions.can_edit, permissions.can_promote) == (True, True)

    def test_an_editor_without_promotion_authority_can_save_but_not_promote(self):
        found = completeness(build_package(FILLED))

        permissions = package_permissions(phase=3, editor=True, promoter=False, completeness=found)

        assert (permissions.can_edit, permissions.can_promote) == (True, False)

    def test_the_promoter_cannot_promote_an_incomplete_package(self):
        found = completeness(build_package(None))

        permissions = package_permissions(phase=3, editor=True, promoter=True, completeness=found)

        assert (permissions.can_edit, permissions.can_promote) == (True, False)

    @pytest.mark.parametrize("phase", [0, 1, 2, 4, 7])
    def test_outside_phase_3_nothing_is_editable(self, phase):
        found = completeness(build_package(FILLED))

        permissions = package_permissions(
            phase=phase, editor=True, promoter=True, completeness=found
        )

        assert (permissions.can_edit, permissions.can_promote) == (False, False)
