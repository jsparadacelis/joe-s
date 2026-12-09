"""Timing route: contract shape, statuses and Spanish errors (RGB-23 B)."""

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings, timing_unit_of_work
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.timing.application.get_project_timing import GetProjectTiming
from backend.app.timing.domain.errors import ProjectNotFound, TimingNotAvailable
from backend.app.timing.domain.project_timing import (
    ActivePause,
    PauseRecord,
    PhaseTiming,
    ProjectTiming,
)
from backend.app.timing.domain.time_tracking import PauseReason

CODE = "PRY-2026-005"
PLAN = (2, 3, 6, 8, 9, 40, 5)


def a_timing(active_pause=None):
    active = [Decimal("2.1"), Decimal("3.0"), Decimal("1.4")] + [Decimal("0.0")] * 4
    paused = [Decimal("0.0"), Decimal("1.0")] + [Decimal("0.0")] * 5
    return ProjectTiming(
        code=CODE,
        current_phase=3,
        phases=tuple(PhaseTiming(i + 1, PLAN[i], active[i], paused[i]) for i in range(7)),
        pauses=(
            PauseRecord(
                date(2026, 11, 2), date(2026, 11, 9), 2, PauseReason.CLIENT_WAIT, Decimal("1.0")
            ),
        ),
        active_pause=active_pause,
        total_active_weeks=Decimal("6.5"),
        total_planned_weeks=73,
        total_paused_weeks=Decimal("1.0"),
        calendar_weeks=Decimal("7.5"),
        deviation_weeks=Decimal("0.4"),
    )


CONTRACT_EXAMPLE = {
    "code": "PRY-2026-005",
    "current_phase": 3,
    "phases": [
        {"phase": 1, "planned_weeks": 2, "active_weeks": 2.1, "paused_weeks": 0.0},
        {"phase": 2, "planned_weeks": 3, "active_weeks": 3.0, "paused_weeks": 1.0},
        {"phase": 3, "planned_weeks": 6, "active_weeks": 1.4, "paused_weeks": 0.0},
        {"phase": 4, "planned_weeks": 8, "active_weeks": 0.0, "paused_weeks": 0.0},
        {"phase": 5, "planned_weeks": 9, "active_weeks": 0.0, "paused_weeks": 0.0},
        {"phase": 6, "planned_weeks": 40, "active_weeks": 0.0, "paused_weeks": 0.0},
        {"phase": 7, "planned_weeks": 5, "active_weeks": 0.0, "paused_weeks": 0.0},
    ],
    "pauses": [
        {
            "from": "2026-11-02",
            "to": "2026-11-09",
            "phase": 2,
            "reason": "client_wait",
            "weeks": 1.0,
        }
    ],
    "active_pause": None,
    "total_active_weeks": 6.5,
    "total_planned_weeks": 73,
    "total_paused_weeks": 1.0,
    "calendar_weeks": 7.5,
    "deviation_weeks": 0.4,
}


@pytest.fixture
def use_case():
    return create_autospec(GetProjectTiming, spec_set=True, instance=True)


@pytest.fixture
def client(use_case):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)
    contexts = []

    @contextmanager
    def fake_unit_of_work(context):
        contexts.append(context)
        yield use_case

    app.dependency_overrides[timing_unit_of_work] = lambda: fake_unit_of_work
    test_client = TestClient(app)
    test_client.contexts = contexts
    return test_client


def test_returns_the_contract_example(client, use_case):
    use_case.execute.return_value = a_timing()

    response = client.get(f"/api/projects/{CODE}/timing")

    assert response.status_code == 200
    assert response.json() == CONTRACT_EXAMPLE
    use_case.execute.assert_called_once_with(CODE)
    assert len(client.contexts) == 1


def test_weeks_are_json_numbers_not_strings(client, use_case):
    use_case.execute.return_value = a_timing()

    body = client.get(f"/api/projects/{CODE}/timing").json()

    assert isinstance(body["phases"][0]["active_weeks"], float)
    assert isinstance(body["deviation_weeks"], float)


def test_an_open_pause_goes_with_to_null_and_as_the_active_pause(client, use_case):
    timing = a_timing(
        active_pause=ActivePause(date(2026, 12, 4), PauseReason.AUTHORITY_WAIT, date(2026, 12, 20))
    )
    open_pause = PauseRecord(date(2026, 12, 4), None, 3, PauseReason.AUTHORITY_WAIT, Decimal("0.7"))
    use_case.execute.return_value = ProjectTiming(
        **{**timing.__dict__, "pauses": (open_pause, *timing.pauses)}
    )

    body = client.get(f"/api/projects/{CODE}/timing").json()

    assert body["active_pause"] == {
        "from": "2026-12-04",
        "reason": "authority_wait",
        "expected_resumption": "2026-12-20",
    }
    assert body["pauses"][0] == {
        "from": "2026-12-04",
        "to": None,
        "phase": 3,
        "reason": "authority_wait",
        "weeks": 0.7,
    }


def test_an_unknown_project_is_404_project_not_found(client, use_case):
    use_case.execute.side_effect = ProjectNotFound(CODE)

    response = client.get(f"/api/projects/{CODE}/timing")

    assert response.status_code == 404
    assert response.json() == {
        "detail": {"code": "project_not_found", "message": f"No existe el proyecto {CODE}."}
    }


def test_without_a_plan_is_404_timing_not_available(client, use_case):
    use_case.execute.side_effect = TimingNotAvailable(CODE)

    response = client.get(f"/api/projects/{CODE}/timing")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "timing_not_available"
    assert response.json()["detail"]["message"] == str(TimingNotAvailable(CODE))
