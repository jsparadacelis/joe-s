"""The demo data is fictitious by construction: checked without a database."""

from collections import Counter
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.external_data.domain.cadastral_reference import validate_cadastral_reference
from backend.app.opportunity.domain.plan import ProjectType, Scale, make_plan
from backend.app.opportunity.domain.scoring import validate_ratings
from backend.app.shared.config import Settings
from backend.app.shared.demo_data import (
    DEMO_STUDY_ID,
    DEMO_STUDY_NAME,
    FICTITIOUS_PREFIX,
    MEMBERS,
    PROJECTS,
    SEED_USER,
    TECHNICAL_DATA,
    fictitious_cadastral_reference,
    is_fictitious_reference,
    team_for_phase,
)
from backend.app.study.domain.context import Qualification, Role
from backend.app.technical_data.domain.catalog import definition_of
from backend.app.technical_data.domain.values import normalize_value
from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import PhaseClock, phase_consumption


class TestStudy:
    def test_has_its_own_fixed_id_apart_from_the_development_study(self):
        assert DEMO_STUDY_ID == "00000000-0000-0000-0000-00000000de00"
        assert DEMO_STUDY_ID != Settings(_env_file=None).dev_study_id

    def test_is_named_as_fictitious(self):
        assert DEMO_STUDY_NAME == "Estudio de demostración (ficticio)"

    def test_the_seed_actor_is_not_a_member_nor_a_person(self):
        assert SEED_USER == "seed"
        assert SEED_USER not in {m.user_id for m in MEMBERS}


class TestMembers:
    def test_there_are_nine(self):
        assert len(MEMBERS) == 9

    def test_every_email_is_example_com(self):
        assert [m.email for m in MEMBERS if not m.email.endswith("@example.com")] == []

    def test_emails_and_user_ids_are_unique_and_normalized(self):
        assert len({m.email for m in MEMBERS}) == 9
        assert len({m.user_id for m in MEMBERS}) == 9
        assert all(m.email == m.email.strip().lower() for m in MEMBERS)

    def test_covers_every_studio_role(self):
        assert {m.role for m in MEMBERS} == set(Role)

    def test_covers_every_qualification(self):
        held = {q for m in MEMBERS for q in m.qualifications}

        assert held == set(Qualification)

    def test_the_partner_is_the_sponsor(self):
        sponsors = [m.role for m in MEMBERS if Qualification.SPONSOR in m.qualifications]

        assert sponsors == [Role.PARTNER]


class TestProjects:
    def test_there_are_eight(self):
        assert len(PROJECTS) == 8

    def test_cover_phases_zero_to_six_at_least_once_and_nothing_beyond(self):
        phases = Counter(p.target_phase for p in PROJECTS)

        assert set(phases) == {0, 1, 2, 3, 4, 5, 6}

    def test_one_active_pause_and_one_overdue_pause(self):
        pauses = Counter(p.pause for p in PROJECTS if p.pause)

        assert pauses == {"active": 1, "overdue": 1}

    def test_names_are_unique_so_a_project_can_be_found_again(self):
        assert len({p.name for p in PROJECTS}) == 8

    def test_ratings_are_valid_for_the_scoring(self):
        for project in PROJECTS:
            validate_ratings(project.ratings)

    def test_paused_projects_have_a_clock_to_stop(self):
        assert all(p.target_phase >= 1 for p in PROJECTS if p.pause)

    def test_phase_zero_projects_carry_no_tracking_data(self):
        assert all(p.traffic_light is None for p in PROJECTS if p.target_phase == 0)

    def test_the_rest_have_a_traffic_light_and_a_milestone(self):
        assert all(p.traffic_light and p.next_milestone for p in PROJECTS if p.target_phase >= 1)

    def test_milestone_dates_spread_inside_and_outside_the_next_seven_days(self):
        """RGB-11 (B): «Hitos en 7 días» has something to count, and something not to."""
        days = [p.milestone_in_days for p in PROJECTS if p.target_phase >= 1]

        assert any(0 <= d <= 7 for d in days)
        assert any(d > 7 for d in days)

    def test_every_project_from_phase_two_has_a_cadastral_reference(self):
        assert all(p.cadastral_index is not None for p in PROJECTS if p.target_phase >= 1)


# The seed opens the pauses with these (see `_pause` in seed_demo): days since they started.
PAUSE_STARTED_DAYS_AGO = {"overdue": 40, "active": 5}
SEED_NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def seeded_light(project):
    """The light the portfolio will calculate for the project, from the clock the seed sets."""
    plan = make_plan(ProjectType(project.project_type), Scale(project.scale)).weeks
    pauses = ()
    if project.pause is not None:
        started = SEED_NOW.date() - timedelta(days=PAUSE_STARTED_DAYS_AGO[project.pause])
        pauses = (PauseSpan(started, None, PauseReason.OTHER),)
    clock = PhaseClock(
        project.target_phase, SEED_NOW - timedelta(days=project.days_in_phase), plan, pauses
    )
    return phase_consumption(clock, SEED_NOW.date())


class TestExpectedTrafficLight:
    """RGB-11 (C): `traffic_light` is the EXPECTED light; the portfolio calculates the real one
    from `days_in_phase`, the plan and the pauses, and this checks they agree."""

    def test_phase_zero_projects_have_no_days_in_phase(self):
        assert all(not p.days_in_phase for p in PROJECTS if p.target_phase == 0)

    def test_every_started_project_says_how_long_it_has_been_in_its_phase(self):
        assert all(p.days_in_phase and p.days_in_phase > 0 for p in PROJECTS if p.target_phase >= 1)

    @pytest.mark.parametrize(
        "project", [p for p in PROJECTS if p.target_phase >= 1], ids=lambda p: p.name
    )
    def test_the_expected_light_is_what_the_clock_calculates(self, project):
        consumption = seeded_light(project)

        assert consumption is not None
        assert consumption.traffic_light.value == project.traffic_light

    @pytest.mark.parametrize(
        "project", [p for p in PROJECTS if p.pause is not None], ids=lambda p: p.name
    )
    def test_a_pause_starts_after_the_project_entered_the_phase(self, project):
        assert project.days_in_phase > PAUSE_STARTED_DAYS_AGO[project.pause]

    def test_the_mix_is_two_green_one_amber_one_red_and_two_paused(self):
        started = [p for p in PROJECTS if p.target_phase >= 1]

        assert Counter((p.traffic_light, p.pause is not None) for p in started) == {
            ("green", False): 2,
            ("amber", False): 1,
            ("red", False): 1,
            ("amber", True): 1,
            ("red", True): 1,
        }

    def test_four_projects_are_at_risk_counting_the_paused_ones(self):
        at_risk = [p for p in PROJECTS if p.traffic_light in ("amber", "red")]

        assert len(at_risk) == 4


class TestCadastralReferences:
    def test_are_valid_references_that_cannot_exist(self):
        for index in range(1, 9):
            reference = fictitious_cadastral_reference(index)

            assert validate_cadastral_reference(reference) == reference
            assert len(reference) == 20
            assert reference.startswith(FICTITIOUS_PREFIX)
            # A real reference starts with seven digits: this prefix can never be one.
            assert not reference[:7].isdigit()

    def test_are_marked_and_distinguishable(self):
        references = {fictitious_cadastral_reference(i) for i in range(1, 9)}

        assert len(references) == 8
        assert all(is_fictitious_reference(r) for r in references)

    def test_a_real_looking_reference_is_not_marked(self):
        assert not is_fictitious_reference("9872023VH5797S0001WX")

    def test_index_out_of_range_is_rejected(self):
        for index in (0, -1, 10_000):
            with pytest.raises(ValueError):
                fictitious_cadastral_reference(index)


class TestTechnicalData:
    def test_every_value_is_valid_for_its_catalog_definition(self):
        for field_id, value in TECHNICAL_DATA.items():
            assert normalize_value(definition_of(field_id), value) == value

    def test_the_overrides_of_every_project_are_valid_too(self):
        for project in PROJECTS:
            for field_id, value in {
                **project.technical_overrides,
                **project.technical_edits,
            }.items():
                assert normalize_value(definition_of(field_id), value) == value

    def test_has_no_ownership_data(self):
        assert not {"owner", "holder", "titular", "ownerName"} & set(TECHNICAL_DATA)


class TestTeam:
    def test_has_no_team_before_phase_two(self):
        assert team_for_phase(0) == team_for_phase(1) == ()

    def test_every_assigned_person_exists_and_every_function_is_known(self):
        from backend.app.access.domain.project_roles import ProjectRole

        user_ids = {m.user_id for m in MEMBERS}
        for phase in range(2, 7):
            for role, user_id in team_for_phase(phase):
                assert user_id in user_ids
                assert ProjectRole(role)

    def test_the_signing_functions_arrive_with_their_phase(self):
        roles = {phase: {r for r, _ in team_for_phase(phase)} for phase in range(2, 7)}

        assert "licensed_signatory" not in roles[3] and "licensed_signatory" in roles[4]
        assert "site_management" not in roles[5] and "site_management" in roles[6]

    def test_each_function_goes_to_someone_holding_its_qualification(self):
        needs = {
            "licensed_signatory": Qualification.LICENSED_SIGNATORY,
            "site_management": Qualification.SITE_MANAGEMENT,
            "sponsor": Qualification.SPONSOR,
        }
        held = {m.user_id: m.qualifications for m in MEMBERS}
        for role, user_id in team_for_phase(6):
            if role in needs:
                assert needs[role] in held[user_id]
