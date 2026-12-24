"""The central permission function. Nobody else decides who may do what.

The promotion matrix comes from the PRD table "Entregable de salida por fase"."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.access.domain.actions import Action
from backend.app.access.domain.actor import Actor, AiActor, PersonActor
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.access.domain.resource import ProjectResource, Resource
from backend.app.lifecycle.domain.phases import validate_phase
from backend.app.study.domain.context import Role

_MANAGEMENT = frozenset({Role.PARTNER, Role.DIRECTOR})

# Phase -> (studio roles, project role) that hold it. Exactly one of the two applies.
_PHASE_AUTHORITY: dict[int, tuple[frozenset[Role], ProjectRole | None]] = {
    0: (_MANAGEMENT, None),
    1: (_MANAGEMENT, None),
    2: (frozenset(), ProjectRole.PROJECT_DIRECTOR),
    3: (frozenset(), ProjectRole.PROJECT_DIRECTOR),
    4: (frozenset(), ProjectRole.LICENSED_SIGNATORY),
    5: (frozenset(), ProjectRole.LICENSED_SIGNATORY),
    6: (frozenset(), ProjectRole.SITE_MANAGEMENT),
    7: (frozenset(), ProjectRole.SPONSOR),
}

_LABELS = {
    Role.PARTNER: "Socio",
    Role.DIRECTOR: "Director",
    ProjectRole.PROJECT_DIRECTOR: "Director de proyecto",
    ProjectRole.TECHNICAL_LEAD: "Líder técnico",
    ProjectRole.ARCHITECT: "Arquitecto",
    ProjectRole.SITE_COLLABORATOR: "Colaborador de obra",
    ProjectRole.LICENSED_SIGNATORY: "Firmante habilitado",
    ProjectRole.SITE_MANAGEMENT: "Dirección facultativa",
    ProjectRole.SPONSOR: "Sponsor",
}

# Functions in a project that edit it (RGB-35). The signing functions are left out on purpose:
# they promote late phases but do not edit the project unless RGB asks for it.
_EDITING_FUNCTIONS = (
    ProjectRole.PROJECT_DIRECTOR,
    ProjectRole.TECHNICAL_LEAD,
    ProjectRole.ARCHITECT,
    ProjectRole.SITE_COLLABORATOR,
)

_PHASE_ACTIONS = frozenset({Action.PROMOTE, Action.APPROVE_DELIVERABLE, Action.EDIT_DELIVERABLE})
# RGB-40: the WIP limit is edited with the same authority as pausing the project.
_PROJECT_RUNNING = frozenset(
    {Action.PAUSE, Action.RESUME, Action.MANAGE_PROJECT_MEMBERS, Action.EDIT_WIP_LIMIT}
)
# RGB-44: taking the study's data out (JSON, CSV, project sheet in PDF) is a management act.
# RGB-42: so is generating and reading the weekly report, which covers every project.
_MANAGEMENT_ONLY = frozenset(
    {
        Action.EDIT_SETTINGS,
        Action.SCORE,
        Action.MANAGE_STUDY_MEMBERS,
        Action.EXPORT_STUDY,
        Action.MANAGE_WEEKLY_REPORT,
    }
)

# RGB-36 and RGB-38: these acts belong to the project's own function, with no substitution by
# the studio's management.
_DOCUMENT_ACTIONS: dict[Action, ProjectRole] = {
    Action.APPROVE_DOCUMENT: ProjectRole.TECHNICAL_LEAD,
    Action.ISSUE_DOCUMENT: ProjectRole.LICENSED_SIGNATORY,
    # RGB-38: recording the promoter's approval or rejection of a change request (decision to
    # confirm with RGB).
    Action.RECORD_CHANGE_DECISION: ProjectRole.PROJECT_DIRECTOR,
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    # Who can do it, as user-facing labels: filled in when the answer is no.
    who: tuple[str, ...] = ()


def who_promotes(phase: int) -> tuple[str, ...]:
    studio_roles, project_role = _PHASE_AUTHORITY[validate_phase(phase)]
    if project_role is not None:
        return (_LABELS[project_role],)
    return tuple(_LABELS[role] for role in (Role.PARTNER, Role.DIRECTOR) if role in studio_roles)


def can(actor: Actor, action: Action, resource: Resource) -> Decision:
    if isinstance(actor, AiActor):
        return Decision(action is Action.READ)
    if action is Action.READ:
        return Decision(True)
    if action in _PHASE_ACTIONS:
        return _phase_decision(actor, resource)
    if action in _PROJECT_RUNNING:
        return _flag(_is_management(actor) or ProjectRole.PROJECT_DIRECTOR in actor.project_roles)
    if action in _DOCUMENT_ACTIONS:
        return _document_decision(actor, resource, _DOCUMENT_ACTIONS[action])
    if action in _MANAGEMENT_ONLY:
        return _flag(_is_management(actor))
    if action is Action.EDIT_NEXT_MILESTONE:
        return _project_steering(actor)
    if action is Action.EDIT_PROJECT:
        return _project_edition(actor)
    if action is Action.CREATE_OPPORTUNITY:
        return _flag(_is_management(actor) or actor.study_role is Role.PROJECT_DIRECTOR)
    return Decision(False)


def _phase_decision(actor: PersonActor, resource: Resource) -> Decision:
    if not isinstance(resource, ProjectResource):
        return Decision(False)
    studio_roles, project_role = _PHASE_AUTHORITY[validate_phase(resource.phase)]
    allowed = actor.study_role in studio_roles or (
        project_role is not None and project_role in actor.project_roles
    )
    return Decision(allowed, () if allowed else who_promotes(resource.phase))


def _document_decision(actor: PersonActor, resource: Resource, function: ProjectRole) -> Decision:
    """Approving, issuing and recording a change decision need that function in the project
    itself; management is not a substitute."""
    allowed = isinstance(resource, ProjectResource) and function in actor.project_roles
    return Decision(allowed, () if allowed else (_LABELS[function],))


def _project_steering(actor: PersonActor) -> Decision:
    """Management or the project's own director, in any phase; a refusal says who can."""
    allowed = _is_management(actor) or ProjectRole.PROJECT_DIRECTOR in actor.project_roles
    if allowed:
        return Decision(True)
    return Decision(
        False,
        (_LABELS[Role.PARTNER], _LABELS[Role.DIRECTOR], _LABELS[ProjectRole.PROJECT_DIRECTOR]),
    )


def _project_edition(actor: PersonActor) -> Decision:
    """Management or an editing function in the project, in any phase; a refusal says who."""
    if _is_management(actor) or any(f in actor.project_roles for f in _EDITING_FUNCTIONS):
        return Decision(True)
    return Decision(
        False,
        (
            _LABELS[Role.PARTNER],
            _LABELS[Role.DIRECTOR],
            *(_LABELS[function] for function in _EDITING_FUNCTIONS),
        ),
    )


def _is_management(actor: PersonActor) -> bool:
    return actor.study_role in _MANAGEMENT


def _flag(allowed: bool) -> Decision:
    return Decision(allowed)
