"""The catalogue of what the export takes and what it leaves out, with the reason (RGB-44)."""

from backend.app.export.domain.entities import (
    EXCLUDED_TABLES,
    EXPORTED_ENTITIES,
    exported_names,
)


def test_no_entity_is_listed_twice():
    names = [entity.name for entity in EXPORTED_ENTITIES]

    assert len(names) == len(set(names))


def test_a_table_is_never_both_exported_and_excluded():
    assert set(exported_names()) & set(EXCLUDED_TABLES) == set()


def test_the_study_comes_first_and_the_audit_is_exported():
    names = exported_names()

    assert names[0] == "studies"
    assert "audit_events" in names


def test_the_external_service_caches_are_excluded_with_a_reason():
    caches = {"cadastral_cache", "plot_cache", "terrain_cache", "pv_cache", "relief_cache"}

    assert caches <= set(EXCLUDED_TABLES)
    assert all(EXCLUDED_TABLES[name].strip() for name in EXCLUDED_TABLES)


def test_platform_tables_are_excluded():
    assert {"schema_migrations", "phase_config"} <= set(EXCLUDED_TABLES)


def test_every_entity_has_a_stable_row_order():
    assert all(entity.order_by for entity in EXPORTED_ENTITIES)


def test_the_supabase_user_id_of_a_member_is_never_exported():
    members = next(e for e in EXPORTED_ENTITIES if e.name == "study_members")

    assert "user_id" in members.omitted_columns


def test_person_columns_and_omitted_columns_do_not_overlap():
    assert all(not (e.person_columns & e.omitted_columns) for e in EXPORTED_ENTITIES)


def test_unclassified_tables_are_those_with_a_study_id_that_nobody_decided():
    from backend.app.export.domain.entities import unclassified_tables

    decided = ["projects", "risks", "plot_cache"]

    assert unclassified_tables(decided) == set()
    assert unclassified_tables([*decided, "future_table"]) == {"future_table"}


def test_the_task_board_tables_are_exported_with_their_authors():
    tasks = next(e for e in EXPORTED_ENTITIES if e.name == "project_tasks")
    commitments = next(e for e in EXPORTED_ENTITIES if e.name == "task_commitments")

    assert tasks.order_by == ("created_at", "id")
    assert tasks.person_columns == {"created_by"}
    assert commitments.order_by == ("created_at", "id")
    assert commitments.person_columns == {"committed_by", "cause_recorded_by"}
