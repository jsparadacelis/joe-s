"""The front end mirrors the traffic light rule for the sample projects; the server is the
reference.

`traffic_light_cases.json` is read by this test and by `frontend/__tests__/lib/timing.test.ts`,
so both sides must give the same light, including the boundaries (80 %, 100 %) and the cases that
the rounded percentage would get wrong (100.2 % is red, 79.6 % is green).
"""

import json
from pathlib import Path

import pytest

from backend.app.timing.domain.traffic_light import consumption_traffic_light

_CASES = json.loads((Path(__file__).parent / "traffic_light_cases.json").read_text())


def test_the_shared_cases_cover_every_light_and_the_rounding_traps():
    pairs = {(case["active"], case["plan"]) for case in _CASES}

    assert {case["expected"] for case in _CASES} == {"green", "amber", "red"}
    assert {(501, 500), (199, 250), (79, 100), (80, 100), (101, 100)} <= pairs


@pytest.mark.parametrize("case", _CASES, ids=[case["name"] for case in _CASES])
def test_the_light_matches_the_cases_shared_with_the_front_end(case):
    assert consumption_traffic_light(case["active"], case["plan"]).value == case["expected"]
