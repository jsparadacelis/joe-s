"""The preliminary-package context asks the central policy; the phase 3 validator is registered."""

from backend.app.briefing.domain.validator import BriefDeliverableValidator
from backend.app.lifecycle.application.validators import VALIDATORS_BY_PHASE
from backend.app.preliminary.domain.validator import PreliminaryPackageValidator


def test_phase_2_is_validated_by_the_brief_requirements():
    assert isinstance(VALIDATORS_BY_PHASE[2], BriefDeliverableValidator)


def test_phase_3_is_validated_by_the_preliminary_package_requirements():
    assert isinstance(VALIDATORS_BY_PHASE[3], PreliminaryPackageValidator)
