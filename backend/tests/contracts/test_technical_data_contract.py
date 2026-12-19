"""Contract of the technical data repository: `FakeTechnicalData` and `PostgresTechnicalData`."""

from datetime import datetime, timezone

import pytest

from backend.app.technical_data.domain.catalog import Source
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.app.technical_data.domain.ports import QueryRecord
from backend.tests.contracts.conftest import STUDY_A, STUDY_B

REFERENCE = "0000000AA0000A0000AA"
QUERIED_AT = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
ADDRESS = TechnicalDatum("address", "Street 1 (edited)", Source.CATASTRO, "Street 1", True)
YEAR = TechnicalDatum("year", "1990", Source.MANUAL, None, False)


def test_saves_and_loads_the_data_over_the_blank_catalog(backend):
    project = backend.add_project(STUDY_A, "PRY-2026-001")

    with backend.unit(STUDY_A) as repos:
        repos.technical_data.save(project, [ADDRESS, YEAR])
    with backend.unit(STUDY_A) as repos:
        loaded = repos.technical_data.load(project)

    assert loaded.get("address") == ADDRESS
    assert loaded.get("year") == YEAR
    assert loaded.get("municipality").value == ""


def test_saving_a_datum_again_replaces_it(backend):
    project = backend.add_project(STUDY_A, "PRY-2026-001")
    with backend.unit(STUDY_A) as repos:
        repos.technical_data.save(project, [YEAR])

    edited = TechnicalDatum("year", "1991", Source.MANUAL, None, True)
    with backend.unit(STUDY_A) as repos:
        repos.technical_data.save(project, [edited])
    with backend.unit(STUDY_A) as repos:
        assert repos.technical_data.load(project).get("year") == edited


def test_an_unknown_project_has_a_blank_sheet_and_no_query(backend):
    unknown = "00000000-0000-0000-0000-00000000ffff"

    with backend.unit(STUDY_A) as repos:
        assert all(datum.value == "" for datum in repos.technical_data.load(unknown).data)
        assert repos.technical_data.last_query(unknown) is None


def test_records_and_replaces_the_last_query(backend):
    project = backend.add_project(STUDY_A, "PRY-2026-001")
    later = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)

    with backend.unit(STUDY_A) as repos:
        assert repos.technical_data.last_query(project) is None
        repos.technical_data.record_query(project, REFERENCE, QUERIED_AT)
    with backend.unit(STUDY_A) as repos:
        assert repos.technical_data.last_query(project) == QueryRecord(REFERENCE, QUERIED_AT)
        repos.technical_data.record_query(project, "1111111BB1111B1111BB", later)
    with backend.unit(STUDY_A) as repos:
        assert repos.technical_data.last_query(project) == QueryRecord(
            "1111111BB1111B1111BB", later
        )


def test_another_study_neither_sees_the_data_nor_the_query(backend):
    project = backend.add_project(STUDY_A, "PRY-2026-001")
    with backend.unit(STUDY_A) as repos:
        repos.technical_data.save(project, [ADDRESS])
        repos.technical_data.record_query(project, REFERENCE, QUERIED_AT)

    with backend.unit(STUDY_B) as repos:
        assert all(datum.value == "" for datum in repos.technical_data.load(project).data)
        assert repos.technical_data.last_query(project) is None


def test_another_study_cannot_write_on_the_project(backend):
    project = backend.add_project(STUDY_A, "PRY-2026-001")
    with backend.unit(STUDY_A) as repos:
        repos.technical_data.save(project, [YEAR])

    with pytest.raises(backend.refused):
        with backend.unit(STUDY_B) as repos:
            repos.technical_data.save(project, [ADDRESS])
    with pytest.raises(backend.refused):
        with backend.unit(STUDY_B) as repos:
            repos.technical_data.record_query(project, REFERENCE, QUERIED_AT)

    with backend.unit(STUDY_A) as repos:
        assert repos.technical_data.load(project).get("address").value == ""
        assert repos.technical_data.load(project).get("year") == YEAR
        assert repos.technical_data.last_query(project) is None
