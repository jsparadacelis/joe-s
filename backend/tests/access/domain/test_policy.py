"""The central permission function: who promotes each phase (PRD matrix) and what an AI cannot do."""

import pytest

from backend.app.access.domain.actions import Action
from backend.app.access.domain.actor import AiActor, PersonActor
from backend.app.access.domain.policy import can
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.access.domain.resource import ProjectResource, StudyResource
from backend.app.study.domain.context import Role

PHASE_ACTIONS = [Action.PROMOTE, Action.APPROVE_DELIVERABLE, Action.EDIT_DELIVERABLE]

# PRD, "Entregable de salida por fase": who promotes each phase.
PROMOTER_BY_PHASE = {
    0: ("study", {Role.PARTNER, Role.DIRECTOR}),
    1: ("study", {Role.PARTNER, Role.DIRECTOR}),
    2: ("project", ProjectRole.PROJECT_DIRECTOR),
    3: ("project", ProjectRole.PROJECT_DIRECTOR),
    4: ("project", ProjectRole.LICENSED_SIGNATORY),
    5: ("project", ProjectRole.LICENSED_SIGNATORY),
    6: ("project", ProjectRole.SITE_MANAGEMENT),
    7: ("project", ProjectRole.SPONSOR),
}


def a_person(role=Role.ARCHITECT, project_roles=()):
    return PersonActor(
        study_id="demo-study",
        user_id="demo-user",
        study_role=role,
        project_roles=frozenset(project_roles),
    )


def at_phase(phase):
    return ProjectResource(project_id="demo-project", phase=phase)


class TestPromotionMatrix:
    @pytest.mark.parametrize("action", PHASE_ACTIONS)
    @pytest.mark.parametrize("phase", [0, 1])
    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_partner_and_director_hold_the_first_two_phases(self, action, phase, role):
        assert can(a_person(role), action, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("phase", [0, 1])
    @pytest.mark.parametrize(
        "role",
        [
            Role.PROJECT_DIRECTOR,
            Role.TECHNICAL_LEAD,
            Role.ARCHITECT,
            Role.SITE_COLLABORATOR,
            Role.ADMINISTRATION,
        ],
    )
    def test_other_study_roles_do_not_hold_the_first_two_phases(self, phase, role):
        assert can(a_person(role), Action.PROMOTE, at_phase(phase)).allowed is False

    @pytest.mark.parametrize("phase", range(2, 8))
    def test_the_project_function_of_that_phase_promotes(self, phase):
        _, function = PROMOTER_BY_PHASE[phase]

        decision = can(a_person(project_roles=[function]), Action.PROMOTE, at_phase(phase))

        assert decision.allowed is True

    @pytest.mark.parametrize("phase", range(2, 8))
    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_partner_and_director_do_not_inherit_the_project_functions(self, phase, role):
        assert can(a_person(role), Action.PROMOTE, at_phase(phase)).allowed is False

    @pytest.mark.parametrize("phase", range(2, 8))
    def test_no_other_project_function_promotes_the_phase(self, phase):
        _, function = PROMOTER_BY_PHASE[phase]
        others = [r for r in ProjectRole if r is not function]

        for other in others:
            assert (
                can(a_person(project_roles=[other]), Action.PROMOTE, at_phase(phase)).allowed
                is False
            )

    @pytest.mark.parametrize("phase", range(2, 8))
    def test_a_person_without_a_role_in_the_project_does_not_promote(self, phase):
        assert (
            can(a_person(Role.PROJECT_DIRECTOR), Action.PROMOTE, at_phase(phase)).allowed is False
        )

    def test_several_project_roles_add_up(self):
        person = a_person(project_roles=[ProjectRole.ARCHITECT, ProjectRole.SPONSOR])

        assert can(person, Action.PROMOTE, at_phase(7)).allowed is True
        assert can(person, Action.PROMOTE, at_phase(6)).allowed is False

    def test_the_matrix_covers_all_eight_phases(self):
        assert sorted(PROMOTER_BY_PHASE) == list(range(8))

    @pytest.mark.parametrize(
        ("phase", "labels"),
        [
            (0, ("Socio", "Director")),
            (2, ("Director de proyecto",)),
            (4, ("Firmante habilitado",)),
            (6, ("Dirección facultativa",)),
            (7, ("Sponsor",)),
        ],
    )
    def test_a_refusal_says_who_can(self, phase, labels):
        decision = can(a_person(), Action.PROMOTE, at_phase(phase))

        assert decision.allowed is False
        assert decision.who == labels

    def test_an_unknown_phase_is_refused_not_guessed(self):
        with pytest.raises(ValueError):
            can(a_person(Role.PARTNER), Action.PROMOTE, at_phase(8))


class TestOtherActions:
    @pytest.mark.parametrize("action", [Action.PAUSE, Action.RESUME, Action.MANAGE_PROJECT_MEMBERS])
    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_management_runs_any_project(self, action, role):
        assert can(a_person(role), action, at_phase(3)).allowed is True

    @pytest.mark.parametrize("action", [Action.PAUSE, Action.RESUME, Action.MANAGE_PROJECT_MEMBERS])
    def test_the_project_director_runs_only_their_project(self, action):
        mine = a_person(Role.PROJECT_DIRECTOR, [ProjectRole.PROJECT_DIRECTOR])
        other = a_person(Role.PROJECT_DIRECTOR)

        assert can(mine, action, at_phase(3)).allowed is True
        assert can(other, action, at_phase(3)).allowed is False

    @pytest.mark.parametrize("action", [Action.PAUSE, Action.RESUME])
    @pytest.mark.parametrize(
        "function",
        [r for r in ProjectRole if r is not ProjectRole.PROJECT_DIRECTOR],
    )
    def test_other_project_functions_do_not_pause(self, action, function):
        assert can(a_person(project_roles=[function]), action, at_phase(3)).allowed is False

    @pytest.mark.parametrize("action", [Action.EDIT_SETTINGS, Action.SCORE])
    def test_settings_and_scoring_are_for_partner_and_director(self, action):
        assert can(a_person(Role.PARTNER), action, StudyResource()).allowed is True
        assert can(a_person(Role.DIRECTOR), action, StudyResource()).allowed is True
        assert can(a_person(Role.ARCHITECT), action, StudyResource()).allowed is False
        assert can(a_person(Role.PROJECT_DIRECTOR), action, StudyResource()).allowed is False

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_exporting_the_study_is_for_partner_and_director(self, role):
        assert can(a_person(role), Action.EXPORT_STUDY, StudyResource()).allowed is True

    @pytest.mark.parametrize("role", [r for r in Role if r not in (Role.PARTNER, Role.DIRECTOR)])
    def test_exporting_the_study_is_refused_to_every_other_role_even_with_every_function(
        self, role
    ):
        person = a_person(role, project_roles=list(ProjectRole))

        assert can(person, Action.EXPORT_STUDY, StudyResource()).allowed is False

    def test_an_ai_agent_never_exports(self):
        assert can(AiActor("assistant"), Action.EXPORT_STUDY, StudyResource()).allowed is False

    @pytest.mark.parametrize("role", list(Role))
    def test_the_weekly_report_is_for_partner_and_director(self, role):
        person = a_person(role, project_roles=list(ProjectRole))
        allowed = role in (Role.PARTNER, Role.DIRECTOR)

        assert can(person, Action.MANAGE_WEEKLY_REPORT, StudyResource()).allowed is allowed

    def test_an_ai_agent_never_launches_the_weekly_report_by_itself(self):
        action = Action.MANAGE_WEEKLY_REPORT

        assert can(AiActor("weekly_report_writer"), action, StudyResource()).allowed is False

    def test_creating_an_opportunity_also_allows_the_project_director(self):
        action = Action.CREATE_OPPORTUNITY

        assert can(a_person(Role.PARTNER), action, StudyResource()).allowed is True
        assert can(a_person(Role.PROJECT_DIRECTOR), action, StudyResource()).allowed is True
        assert can(a_person(Role.ARCHITECT), action, StudyResource()).allowed is False

    @pytest.mark.parametrize("role", list(Role))
    def test_every_member_reads(self, role):
        assert can(a_person(role), Action.READ, StudyResource()).allowed is True


class TestEditNextMilestone:
    """RGB-11 (B): the next milestone is edited by management or the project's own director."""

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    @pytest.mark.parametrize("phase", range(8))
    def test_management_edits_it_in_any_phase(self, role, phase):
        assert can(a_person(role), Action.EDIT_NEXT_MILESTONE, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("phase", range(8))
    def test_the_project_director_of_that_project_edits_it(self, phase):
        mine = a_person(Role.PROJECT_DIRECTOR, [ProjectRole.PROJECT_DIRECTOR])

        assert can(mine, Action.EDIT_NEXT_MILESTONE, at_phase(phase)).allowed is True

    def test_a_project_director_of_another_project_does_not(self):
        other = a_person(Role.PROJECT_DIRECTOR)

        assert can(other, Action.EDIT_NEXT_MILESTONE, at_phase(2)).allowed is False

    @pytest.mark.parametrize(
        "function", [r for r in ProjectRole if r is not ProjectRole.PROJECT_DIRECTOR]
    )
    def test_other_project_functions_do_not(self, function):
        person = a_person(project_roles=[function])

        assert can(person, Action.EDIT_NEXT_MILESTONE, at_phase(3)).allowed is False

    def test_a_refusal_says_who_can(self):
        decision = can(a_person(Role.ARCHITECT), Action.EDIT_NEXT_MILESTONE, at_phase(3))

        assert decision.who == ("Socio", "Director", "Director de proyecto")

    def test_an_ai_actor_never_edits_it(self):
        ai = AiActor(name="weekly-report")

        assert can(ai, Action.EDIT_NEXT_MILESTONE, at_phase(3)).allowed is False


class TestEditProject:
    """RGB-35: the preliminary package is saved by anyone who edits the project, not only by
    the phase's promoter."""

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    @pytest.mark.parametrize("phase", range(8))
    def test_management_edits_the_project_in_any_phase(self, role, phase):
        assert can(a_person(role), Action.EDIT_PROJECT, at_phase(phase)).allowed is True

    @pytest.mark.parametrize(
        "function",
        [
            ProjectRole.PROJECT_DIRECTOR,
            ProjectRole.TECHNICAL_LEAD,
            ProjectRole.ARCHITECT,
            ProjectRole.SITE_COLLABORATOR,
        ],
    )
    @pytest.mark.parametrize("phase", range(8))
    def test_the_editing_project_functions_edit_it(self, function, phase):
        assert can(a_person(project_roles=[function]), Action.EDIT_PROJECT, at_phase(phase)).allowed

    @pytest.mark.parametrize(
        "function",
        [ProjectRole.LICENSED_SIGNATORY, ProjectRole.SITE_MANAGEMENT, ProjectRole.SPONSOR],
    )
    def test_the_signing_functions_do_not_edit_the_project(self, function):
        assert (
            can(a_person(project_roles=[function]), Action.EDIT_PROJECT, at_phase(3)).allowed
            is False
        )

    @pytest.mark.parametrize(
        "role",
        [
            Role.PROJECT_DIRECTOR,
            Role.TECHNICAL_LEAD,
            Role.ARCHITECT,
            Role.SITE_COLLABORATOR,
            Role.ADMINISTRATION,
        ],
    )
    def test_a_person_without_a_role_in_the_project_does_not_edit_it(self, role):
        assert can(a_person(role), Action.EDIT_PROJECT, at_phase(3)).allowed is False

    def test_administration_does_not_edit_the_project_even_with_a_signing_function(self):
        person = a_person(Role.ADMINISTRATION, project_roles=[ProjectRole.LICENSED_SIGNATORY])

        assert can(person, Action.EDIT_PROJECT, at_phase(3)).allowed is False

    def test_editing_the_project_is_not_promoting_it(self):
        architect = a_person(project_roles=[ProjectRole.ARCHITECT])

        assert can(architect, Action.EDIT_PROJECT, at_phase(3)).allowed is True
        assert can(architect, Action.PROMOTE, at_phase(3)).allowed is False

    def test_the_ai_actor_cannot_edit_the_project(self):
        assert can(AiActor(name="weekly-report"), Action.EDIT_PROJECT, at_phase(3)).allowed is False

    def test_a_refusal_says_who_can(self):
        decision = can(a_person(), Action.EDIT_PROJECT, at_phase(3))

        assert decision.allowed is False
        assert decision.who == (
            "Socio",
            "Director",
            "Director de proyecto",
            "Líder técnico",
            "Arquitecto",
            "Colaborador de obra",
        )


class TestDocumentActions:
    """RGB-36: the two documentary acts belong to the project's own roles, with no substitution
    by the studio's management."""

    @pytest.mark.parametrize("phase", range(8))
    def test_the_technical_lead_of_the_project_approves(self, phase):
        person = a_person(project_roles=[ProjectRole.TECHNICAL_LEAD])

        assert can(person, Action.APPROVE_DOCUMENT, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("phase", range(8))
    def test_the_licensed_signatory_of_the_project_issues(self, phase):
        person = a_person(project_roles=[ProjectRole.LICENSED_SIGNATORY])

        assert can(person, Action.ISSUE_DOCUMENT, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("phase", range(8))
    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_management_cannot_substitute_them(self, role, phase):
        assert can(a_person(role), Action.APPROVE_DOCUMENT, at_phase(phase)).allowed is False
        assert can(a_person(role), Action.ISSUE_DOCUMENT, at_phase(phase)).allowed is False

    @pytest.mark.parametrize("action", [Action.APPROVE_DOCUMENT, Action.ISSUE_DOCUMENT])
    @pytest.mark.parametrize(
        "function",
        [
            r
            for r in ProjectRole
            if r not in (ProjectRole.TECHNICAL_LEAD, ProjectRole.LICENSED_SIGNATORY)
        ],
    )
    def test_no_other_project_function_holds_them(self, action, function):
        assert can(a_person(project_roles=[function]), action, at_phase(3)).allowed is False

    def test_approving_does_not_issue_and_the_other_way_round(self):
        technical_lead = a_person(project_roles=[ProjectRole.TECHNICAL_LEAD])
        signatory = a_person(project_roles=[ProjectRole.LICENSED_SIGNATORY])

        assert can(technical_lead, Action.ISSUE_DOCUMENT, at_phase(4)).allowed is False
        assert can(signatory, Action.APPROVE_DOCUMENT, at_phase(4)).allowed is False

    @pytest.mark.parametrize(
        ("action", "who"),
        [
            (Action.APPROVE_DOCUMENT, ("Líder técnico",)),
            (Action.ISSUE_DOCUMENT, ("Firmante habilitado",)),
        ],
    )
    def test_a_refusal_says_who_can(self, action, who):
        assert can(a_person(), action, at_phase(4)).who == who

    @pytest.mark.parametrize("action", [Action.APPROVE_DOCUMENT, Action.ISSUE_DOCUMENT])
    def test_they_need_a_project(self, action):
        assert (
            can(
                a_person(project_roles=[ProjectRole.TECHNICAL_LEAD]), action, StudyResource()
            ).allowed
            is False
        )

    @pytest.mark.parametrize("action", [Action.APPROVE_DOCUMENT, Action.ISSUE_DOCUMENT])
    def test_the_ai_actor_cannot(self, action):
        assert can(AiActor(name="weekly-report"), action, at_phase(4)).allowed is False


class TestRecordChangeDecision:
    """RGB-38: recording the promoter's approval or rejection of a change request belongs to
    the project's own director, with no substitution by the studio's management (decision to
    confirm with RGB)."""

    @pytest.mark.parametrize("phase", range(8))
    def test_the_project_director_of_the_project_records_it(self, phase):
        person = a_person(project_roles=[ProjectRole.PROJECT_DIRECTOR])

        assert can(person, Action.RECORD_CHANGE_DECISION, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR, Role.PROJECT_DIRECTOR])
    def test_a_studio_role_without_the_function_in_the_project_cannot(self, role):
        assert can(a_person(role), Action.RECORD_CHANGE_DECISION, at_phase(3)).allowed is False

    @pytest.mark.parametrize(
        "function", [r for r in ProjectRole if r is not ProjectRole.PROJECT_DIRECTOR]
    )
    def test_no_other_project_function_holds_it(self, function):
        person = a_person(project_roles=[function])

        assert can(person, Action.RECORD_CHANGE_DECISION, at_phase(3)).allowed is False

    def test_a_refusal_says_who_can(self):
        decision = can(a_person(), Action.RECORD_CHANGE_DECISION, at_phase(3))

        assert decision.allowed is False
        assert decision.who == ("Director de proyecto",)

    def test_it_needs_a_project(self):
        person = a_person(project_roles=[ProjectRole.PROJECT_DIRECTOR])

        assert can(person, Action.RECORD_CHANGE_DECISION, StudyResource()).allowed is False

    def test_the_ai_actor_cannot(self):
        decision = can(AiActor(name="weekly-report"), Action.RECORD_CHANGE_DECISION, at_phase(3))

        assert decision.allowed is False

    def test_the_action_value(self):
        assert Action.RECORD_CHANGE_DECISION.value == "record_change_decision"


class TestEditWipLimit:
    """RGB-40: the WIP limit of a project is edited with the same authority as pausing it."""

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    @pytest.mark.parametrize("phase", range(8))
    def test_management_edits_it_in_any_phase(self, role, phase):
        assert can(a_person(role), Action.EDIT_WIP_LIMIT, at_phase(phase)).allowed is True

    @pytest.mark.parametrize("phase", range(8))
    def test_the_project_director_of_that_project_edits_it(self, phase):
        person = a_person(Role.PROJECT_DIRECTOR, [ProjectRole.PROJECT_DIRECTOR])

        assert can(person, Action.EDIT_WIP_LIMIT, at_phase(phase)).allowed is True

    def test_a_project_director_of_another_project_does_not(self):
        assert (
            can(a_person(Role.PROJECT_DIRECTOR), Action.EDIT_WIP_LIMIT, at_phase(3)).allowed
            is False
        )

    @pytest.mark.parametrize(
        "function", [r for r in ProjectRole if r is not ProjectRole.PROJECT_DIRECTOR]
    )
    def test_no_other_project_function_edits_it(self, function):
        person = a_person(project_roles=[function])

        assert can(person, Action.EDIT_WIP_LIMIT, at_phase(3)).allowed is False

    def test_the_ai_actor_cannot(self):
        assert (
            can(AiActor(name="weekly-report"), Action.EDIT_WIP_LIMIT, at_phase(3)).allowed is False
        )

    def test_the_action_value(self):
        assert Action.EDIT_WIP_LIMIT.value == "edit_wip_limit"


class TestAiActor:
    @pytest.mark.parametrize("action", [a for a in Action if a is not Action.READ])
    def test_an_ai_actor_has_no_permission_to_change_anything(self, action):
        resource = at_phase(2)

        decision = can(AiActor(name="weekly-report"), action, resource)

        assert decision.allowed is False

    @pytest.mark.parametrize("phase", range(8))
    def test_an_ai_actor_never_promotes_in_any_phase(self, phase):
        assert can(AiActor(name="weekly-report"), Action.PROMOTE, at_phase(phase)).allowed is False

    def test_an_ai_actor_may_read_to_propose(self):
        assert can(AiActor(name="weekly-report"), Action.READ, StudyResource()).allowed is True

    def test_every_state_changing_action_is_refused_to_the_ai(self):
        """If a new action is added, the AI must be refused unless it is explicitly a read."""
        readers = {a for a in Action if can(AiActor(name="x"), a, at_phase(2)).allowed}

        assert readers == {Action.READ}
