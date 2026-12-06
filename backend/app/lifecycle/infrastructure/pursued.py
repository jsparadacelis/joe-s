"""The lifecycle's "pursued project" rule as one SQL fragment, shared by every read model.

`discards_project` (domain) says which recorded decision takes a project out of the study's
lists; this fragment applies the same rule inside a query, so a list keeps its single query and
stays under the transaction's RLS. Built from the domain enums, never from literals.
"""

from __future__ import annotations

import re

from backend.app.lifecycle.domain.promotion import Action, PromotionOutcome

_ALIAS = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def pursued_project(alias: str) -> str:
    """`WHERE` condition, true for a project of `projects <alias>` that is still pursued."""
    if not _ALIAS.fullmatch(alias):
        raise ValueError(f"not a plain SQL identifier: {alias!r}")
    return (
        "NOT EXISTS (SELECT 1 FROM promotions discarded "
        f"WHERE discarded.project_id = {alias}.id "
        f"AND discarded.action = '{Action.DO_NOT_PURSUE.value}' "
        f"AND discarded.outcome = '{PromotionOutcome.OK.value}')"
    )
