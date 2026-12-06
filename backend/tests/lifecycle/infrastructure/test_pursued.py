"""The shared SQL fragment of "pursued project" agrees with the domain rule (real Postgres)."""

import psycopg
import pytest

from backend.app.lifecycle.domain.promotion import Action, PromotionOutcome, discards_project
from backend.app.lifecycle.infrastructure.pursued import pursued_project
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"

# Every combination the `promotions` table accepts, one project each.
DECISIONS = [(action, outcome) for action in Action for outcome in PromotionOutcome]


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PARTNER)


def code_of(action, outcome):
    return f"P-{action.value}-{outcome.value}"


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
            "(%s, 'P-none', 'Undecided (sample)', 0), (%s, 'P-none', 'Other study (sample)', 0)",
            (STUDY_A, STUDY_B),
        )
        for action, outcome in DECISIONS:
            code = code_of(action, outcome)
            admin.execute(
                "INSERT INTO projects (study_id, code, name, current_phase) VALUES (%s, %s, %s, 0)",
                (STUDY_A, code, f"{code} (sample)"),
            )
            to_phase = 1 if action is Action.PROMOTE else None
            reason = None if action is Action.PROMOTE else "Reason (sample)"
            admin.execute(
                "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, "
                "user_id, outcome, reason) SELECT study_id, id, %s, 0, %s, 'user-1', %s, %s "
                "FROM projects WHERE code = %s",
                (action.value, to_phase, outcome.value, reason, code),
            )
    return url


def pursued_codes(url, study_id=STUDY_A, alias="p"):
    with study_transaction(url, a_context(study_id)) as conn:
        rows = conn.execute(
            f"SELECT {alias}.code FROM projects {alias} WHERE {pursued_project(alias)}"
        ).fetchall()
    return sorted(code for (code,) in rows)


def test_leaves_out_exactly_the_projects_the_domain_rule_discards(url):
    expected = sorted(
        ["P-none"]
        + [
            code_of(action, outcome)
            for action, outcome in DECISIONS
            if not discards_project(0, action, outcome)
        ]
    )

    assert pursued_codes(url) == expected
    assert code_of(Action.DO_NOT_PURSUE, PromotionOutcome.OK) not in expected


def test_works_with_any_table_alias(url):
    assert pursued_codes(url, alias="proj") == pursued_codes(url, alias="p")


def test_stays_under_the_row_level_security_of_the_study(url):
    assert pursued_codes(url, STUDY_B) == ["P-none"]


@pytest.mark.parametrize("alias", ["p; DROP TABLE projects", "1p", ""])
def test_rejects_an_alias_that_is_not_a_plain_identifier(alias):
    with pytest.raises(ValueError):
        pursued_project(alias)


def test_a_project_discarded_as_an_opportunity_and_promoted_later_is_pursued_again(url):
    """Production regression (RGB-11 slice A): the decision only counts while in phase 0."""
    code = code_of(Action.DO_NOT_PURSUE, PromotionOutcome.OK)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("UPDATE projects SET current_phase = 1 WHERE code = %s", (code,))

    assert code in pursued_codes(url)
    assert not discards_project(1, Action.DO_NOT_PURSUE, PromotionOutcome.OK)
