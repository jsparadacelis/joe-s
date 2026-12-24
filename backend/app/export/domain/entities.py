"""What the study export takes and what it leaves out, with the reason (RGB-44).

Every business table with a `study_id` must be in one of the two lists: an integration test
compares them with the migrated schema, so a future migration that adds a table fails until
someone decides which list it belongs to.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ExportedEntity:
    """A table of the study, exported whole.

    `order_by` makes the row order stable (ends in a unique key). `person_columns` hold who did
    something: the Supabase Auth subject is replaced by the member's email. `omitted_columns`
    are not exported at all.
    """

    name: str
    order_by: tuple[str, ...]
    person_columns: frozenset[str] = frozenset()
    omitted_columns: frozenset[str] = frozenset()


def _entity(
    name: str,
    *order_by: str,
    people: tuple[str, ...] = (),
    omit: tuple[str, ...] = (),
) -> ExportedEntity:
    return ExportedEntity(name, order_by, frozenset(people), frozenset(omit))


EXPORTED_ENTITIES: tuple[ExportedEntity, ...] = (
    _entity("studies", "id"),
    _entity("study_members", "invited_at", "id", people=("invited_by",), omit=("user_id",)),
    _entity("projects", "code", "id", people=("responsible_id",)),
    _entity("project_members", "assigned_at", "id", people=("assigned_by",)),
    _entity("project_plans", "confirmed_at", "id", people=("confirmed_by",)),
    _entity("opportunities", "created_at", "id"),
    _entity("opportunity_scorings", "project_id", "version", "id", people=("scored_by",)),
    _entity("scoring_settings", "id"),
    _entity("plan_templates", "project_type", "id"),
    _entity("scale_factors", "scale", "id"),
    _entity("exit_deliverables", "project_id", "phase", "id"),
    _entity("frozen_versions", "project_id", "phase", "version", "id", people=("frozen_by",)),
    _entity("promotions", "created_at", "id", people=("user_id",)),
    _entity("internal_milestones", "project_id", "phase", "due_date", "id"),
    _entity("pauses", "created_at", "id", people=("opened_by", "closed_by")),
    _entity("preliminary_packages", "project_id", people=("client_approval_registered_by",)),
    _entity("technical_data", "project_id", "field_id"),
    _entity("technical_data_queries", "project_id", "cadastral_reference", "queried_at"),
    _entity(
        "deliverables",
        "project_id",
        "phase",
        "name",
        "id",
        people=("author", "reviewer", "approver", "signatory"),
    ),
    _entity(
        "deliverable_versions",
        "deliverable_id",
        "version",
        people=("author", "reviewer", "approver", "signatory", "frozen_by"),
    ),
    _entity("change_requests", "created_at", "id", people=("decided_by",)),
    _entity("risks", "created_at", "id"),
    _entity("project_tasks", "created_at", "id", people=("created_by",)),
    _entity(
        "task_commitments",
        "created_at",
        "id",
        people=("committed_by", "cause_recorded_by"),
    ),
    _entity("decisions", "created_at", "id", people=("decided_by", "recorded_by")),
    _entity("municipal_procedures", "created_at", "id"),
    _entity("municipal_requirements", "procedure_id", "position", "id"),
    _entity("municipal_requirement_tasks", "requirement_id", "position", "id"),
    # RGB-42: what each run sent to Claude and what came back (codes and figures, no names).
    _entity("ai_runs", "started_at", "id", people=("started_by",)),
    _entity("weekly_reports", "week_start", "id"),
    _entity("audit_events", "id", people=("user_id",)),
)

_CACHE = "Cache of an external service ({}): rebuilt on the next query, not a study datum."

EXCLUDED_TABLES: Mapping[str, str] = {
    "cadastral_cache": _CACHE.format("Catastro"),
    "plot_cache": _CACHE.format("plot geometry"),
    "terrain_cache": _CACHE.format("terrain profile"),
    "pv_cache": _CACHE.format("photovoltaic yield"),
    "relief_cache": _CACHE.format("relief"),
    "schema_migrations": "Migration bookkeeping of the platform: not a study datum.",
    "phase_config": "Phase configuration from the PRD, shared by every study: not a study datum.",
}


def exported_names() -> tuple[str, ...]:
    return tuple(entity.name for entity in EXPORTED_ENTITIES)


def unclassified_tables(tables_with_study_id: Iterable[str]) -> set[str]:
    """The tables with a `study_id` that are neither exported nor excluded with a reason."""
    return set(tables_with_study_id) - set(exported_names()) - set(EXCLUDED_TABLES)
