"""Weekly job (RGB-42): generate the draft of the current week for one study.

    python -m backend.app.weekly_report.run --study <id>

Safe to repeat: an existing report is left as it is. Exit code 0 when there is a report or
nothing to report, 1 when the generation failed (the cause is in `ai_runs`), 2 for bad arguments.
"""

from __future__ import annotations

import argparse
import sys
from uuid import UUID

from backend.app.api.dependencies import draft_writer, generate_weekly_report_builder
from backend.app.shared.config import Settings
from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import RequestContext, Role
from backend.app.weekly_report.application.generate_weekly_report import GenerateWeeklyReport
from backend.app.weekly_report.domain.errors import (
    NoActiveProjects,
    ReportAlreadyExists,
    ReportNotDraft,
    WeeklyReportError,
)

JOB_USER = "weekly-report-job"


def _study_exists(settings: Settings, context: RequestContext) -> bool:
    with study_transaction(settings.database_url, context) as conn:
        return (
            conn.execute(
                "SELECT 1 FROM studies WHERE id = %s::uuid", (context.study_id,)
            ).fetchone()
            is not None
        )


def _use_case(settings: Settings, context: RequestContext) -> GenerateWeeklyReport:
    return generate_weekly_report_builder(settings, draft_writer(settings))(context)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera el borrador del reporte semanal.")
    parser.add_argument("--study", required=True, type=UUID, help="id del estudio")
    args = parser.parse_args(argv)
    settings = Settings()
    # No person launches it: it acts with the authority of a director, under its own name.
    context = RequestContext(study_id=str(args.study), user_id=JOB_USER, role=Role.DIRECTOR)
    if not _study_exists(settings, context):
        print("Error: no existe el estudio.", file=sys.stderr)
        return 1
    try:
        report = _use_case(settings, context).execute(context, replace=False)
    except (ReportAlreadyExists, ReportNotDraft, NoActiveProjects) as nothing_to_do:
        print(f"Sin cambios ({nothing_to_do.code}): {nothing_to_do.message}")
        return 0
    except WeeklyReportError as error:
        print(f"Error ({error.code}): {error.message}", file=sys.stderr)
        return 1
    print(f"Borrador de la semana {report.week_start.isoformat()} generado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
