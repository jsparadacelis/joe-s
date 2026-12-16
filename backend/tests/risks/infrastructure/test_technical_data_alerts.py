"""TechnicalDataAlerts (RGB-39): the `ActiveAlerts` port over the cross-data alerts of RGB-31.

Names fixed here: `backend.app.risks.infrastructure.technical_data_alerts.TechnicalDataAlerts(
conn)` with `alerts_of(project_id) -> list[AlertRef]`, recalculated on every call from the
saved technical data and the project sheet (same rules as `GET /alerts`), inside the RLS of the
business transaction. Read only: it writes nothing.
"""

import psycopg
import pytest

from backend.app.risks.domain.risk import AlertRef
from backend.app.risks.infrastructure.technical_data_alerts import TechnicalDataAlerts
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.ARCHITECT)


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 2)",
            (STUDY_A, CODE),
        )
    return url


def project_id(url):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute("SELECT id::text FROM projects WHERE code = %s", (CODE,)).fetchone()[0]


def put_data(url, **values):
    with psycopg.connect(url, autocommit=True) as admin:
        for field_id, value in values.items():
            admin.execute(
                "INSERT INTO technical_data (study_id, project_id, field_id, value, source) "
                "SELECT study_id, id, %s, %s, 'manual' FROM projects WHERE code = %s",
                (field_id, value, CODE),
            )


def alerts_of(url, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return TechnicalDataAlerts(conn).alerts_of(project_id(url))


def test_a_project_without_data_has_no_alerts(url):
    assert alerts_of(url) == []


def test_the_saved_data_raise_alerts_with_code_severity_and_texts(url):
    put_data(url, year="1960", slope="12")

    found = alerts_of(url)

    assert [alert.code for alert in found] == ["pre_1980_building", "steep_slope"]
    assert all(isinstance(alert, AlertRef) for alert in found)
    assert all(alert.severity in ("info", "warning") for alert in found)
    assert all(alert.message and alert.suggestion for alert in found)


def test_another_study_sees_no_alerts(url):
    put_data(url, year="1960")

    assert alerts_of(url, study_id=STUDY_B) == []
