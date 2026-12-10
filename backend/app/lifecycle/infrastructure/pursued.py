"""The lifecycle's "pursued project" rule as one SQL fragment, shared by every read model.

`discards_project` (domain) says when a recorded decision keeps a project out of the study's
lists (a do-not-pursue decision, while the project is still an opportunity); this fragment
applies the same rule inside a query, so a list keeps its single query and stays under the
transaction's RLS. Built from the domain enums, never from literals.
"""

from __future__ import annotations

import re

from backend.app.lifecycle.domain.promotion import DISCARDABLE_PHASE, Action, PromotionOutcome

_ALIAS = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def discard_reason(alias: str) -> str:
    """`SELECT` expression with the reason of the decision that discards the project, or NULL.

    Like `pursued_project`, it is built from the domain enums and only means something while the
    project is still an opportunity: callers hide it once the project moves on.
    """
    if not _ALIAS.fullmatch(alias):
        raise ValueError(f"not a plain SQL identifier: {alias!r}")
    return (
        "(SELECT discarded.reason FROM promotions discarded "
        f"WHERE discarded.project_id = {alias}.id "
        f"AND discarded.action = '{Action.DO_NOT_PURSUE.value}' "
        f"AND discarded.outcome = '{PromotionOutcome.OK.value}' "
        "ORDER BY discarded.created_at DESC LIMIT 1)"
    )


def pursued_project(alias: str) -> str:
    """`WHERE` condition, true for a project of `projects <alias>` that is still pursued."""
    if not _ALIAS.fullmatch(alias):
        raise ValueError(f"not a plain SQL identifier: {alias!r}")
    # A project is discarded only while it is still in the discardable phase (see
    # `discards_project`): promoted afterwards, the old decision no longer counts.
    return (
        f"NOT ({alias}.current_phase = {DISCARDABLE_PHASE} "
        "AND EXISTS (SELECT 1 FROM promotions discarded "
        f"WHERE discarded.project_id = {alias}.id "
        f"AND discarded.action = '{Action.DO_NOT_PURSUE.value}' "
        f"AND discarded.outcome = '{PromotionOutcome.OK.value}'))"
    )
