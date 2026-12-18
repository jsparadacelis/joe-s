from datetime import datetime, timezone

import pytest

from backend.app.lifecycle.domain.promotion import (
    DISCARDABLE_PHASE,
    Action,
    Promotion,
    PromotionOutcome,
    discards_project,
)


def a_promotion(**overrides):
    values = {
        "study_id": "demo-study",
        "project_id": "demo-project",
        "action": Action.PROMOTE,
        "from_phase": 2,
        "to_phase": 3,
        "user_id": "demo-user",
    }
    return Promotion(**{**values, **overrides})


class TestPromote:
    def test_goes_to_the_following_phase(self):
        promotion = a_promotion()

        assert (promotion.from_phase, promotion.to_phase, promotion.outcome) == (
            2,
            3,
            PromotionOutcome.OK,
        )

    @pytest.mark.parametrize("target", [2, 4, None])
    def test_must_target_exactly_the_next_phase(self, target):
        with pytest.raises(ValueError):
            a_promotion(to_phase=target)

    def test_closing_phase_cannot_be_promoted(self):
        with pytest.raises(ValueError):
            a_promotion(from_phase=7, to_phase=8)


class TestHold:
    def test_requires_a_reason_and_keeps_the_phase(self):
        promotion = a_promotion(
            action=Action.HOLD, to_phase=None, reason="Missing topographic survey"
        )

        assert (promotion.to_phase, promotion.reason) == (None, "Missing topographic survey")

    @pytest.mark.parametrize("reason", [None, "", "  "])
    def test_rejects_a_missing_reason(self, reason):
        with pytest.raises(ValueError):
            a_promotion(action=Action.HOLD, to_phase=None, reason=reason)

    def test_has_no_target_phase(self):
        with pytest.raises(ValueError):
            a_promotion(action=Action.HOLD, to_phase=3, reason="x")


class TestDoNotPursue:
    def test_only_from_the_opportunity_phase(self):
        promotion = a_promotion(
            action=Action.DO_NOT_PURSUE, from_phase=0, to_phase=None, reason="Below threshold"
        )

        assert promotion.action is Action.DO_NOT_PURSUE

    @pytest.mark.parametrize("phase", [1, 3, 7])
    def test_rejected_from_any_other_phase(self, phase):
        with pytest.raises(ValueError):
            a_promotion(action=Action.DO_NOT_PURSUE, from_phase=phase, to_phase=None, reason="x")

    def test_requires_a_reason(self):
        with pytest.raises(ValueError):
            a_promotion(action=Action.DO_NOT_PURSUE, from_phase=0, to_phase=None, reason=None)


class TestDiscardsProject:
    """RGB-11: a recorded do-not-pursue decision takes the project out of the study's lists while
    it is still an opportunity; promoted afterwards, it is pursued again."""

    def test_a_successful_do_not_pursue_discards_an_opportunity(self):
        assert discards_project(0, Action.DO_NOT_PURSUE, PromotionOutcome.OK)

    def test_the_discardable_phase_is_the_opportunity(self):
        assert DISCARDABLE_PHASE == 0

    @pytest.mark.parametrize("phase", [1, 3, 7])
    def test_a_discarded_opportunity_promoted_later_is_pursued_again(self, phase):
        assert not discards_project(phase, Action.DO_NOT_PURSUE, PromotionOutcome.OK)

    def test_a_rejected_do_not_pursue_does_not(self):
        assert not discards_project(0, Action.DO_NOT_PURSUE, PromotionOutcome.REJECTED)

    @pytest.mark.parametrize("action", [Action.PROMOTE, Action.HOLD])
    @pytest.mark.parametrize("outcome", list(PromotionOutcome))
    def test_promotions_and_holds_never_do(self, action, outcome):
        assert not discards_project(0, action, outcome)


class TestRecordedAt:
    """RGB-11 (C): the instant a decision happened; None leaves it to the database clock."""

    def test_defaults_to_none(self):
        assert a_promotion().recorded_at is None

    def test_carries_the_instant_it_is_given(self):
        moment = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)

        assert a_promotion(recorded_at=moment).recorded_at == moment
