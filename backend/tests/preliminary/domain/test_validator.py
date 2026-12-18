"""The phase 3 deliverable validator: the generic promotion route cannot skip the package."""

from backend.app.preliminary.domain.validator import PreliminaryPackageValidator


def test_a_full_package_has_nothing_missing():
    validator = PreliminaryPackageValidator()

    missing = validator.validate(
        {
            "preliminary_package": {
                "alternatives": ["Rehabilitation (sample)"],
                "target_cost": 250000,
                "materiality_links": ["https://example.test/anteproyecto"],
                "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"},
            }
        }
    )

    assert missing == []


def test_an_empty_content_reports_every_requirement():
    validator = PreliminaryPackageValidator()

    assert validator.validate({}) == [
        "Alternativas estudiadas",
        "Coste objetivo",
        "Materialidad e imágenes",
        "Aprobación del cliente",
    ]
