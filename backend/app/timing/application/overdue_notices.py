"""The person's notices of overdue pauses (RGB-21).

Read only: no write, no audit, nothing changes a state. A notice is shown to whoever may resume
the project (the same `Action.RESUME` decision `PauseService` asks): management of the studio
and the project director assigned to it. Everyone else gets an empty list.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.notice import PauseOverdueNotice, sort_notices
from backend.app.timing.domain.ports import OverduePauseReader, RoleDirectory
from backend.app.timing.domain.traffic_light import clock_day


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class NoticeList:
    notices: list[PauseOverdueNotice]

    @property
    def count(self) -> int:
        return len(self.notices)


class OverdueNotices:
    def __init__(
        self,
        pauses: OverduePauseReader,
        roles: RoleDirectory,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._pauses = pauses
        self._roles = roles
        self._clock = clock

    def execute(self, context: RequestContext) -> NoticeList:
        today = clock_day(self._clock())
        found = self._pauses.list_overdue(today)
        if not found:
            return NoticeList([])
        roles = self._roles.roles_by_project(context, [p.project_id for p in found])
        notices = []
        for paused in found:
            project_roles = roles.get(paused.project_id, frozenset())
            if not decide(
                context, Action.RESUME, paused.project_id, paused.phase, project_roles
            ).allowed:
                continue
            notice = PauseOverdueNotice.of(paused, today)
            if notice is not None:
                notices.append(notice)
        return NoticeList(sort_notices(notices))
