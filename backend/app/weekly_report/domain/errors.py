"""Rejections of the weekly report. Messages are user-facing Spanish text; the internal cause of
a failed run is only in `ai_runs`."""

from __future__ import annotations


class WeeklyReportError(Exception):
    code = "weekly_report_error"
    message = "No se ha podido completar la operación."

    def __init__(self) -> None:
        super().__init__(self.code)


class ReportNotFound(WeeklyReportError):
    code = "report_not_found"
    message = "No hay reporte de esa semana."


class InvalidWeek(WeeklyReportError):
    code = "invalid_field"
    message = "La semana debe ser un lunes con formato AAAA-MM-DD."


class ReportAlreadyExists(WeeklyReportError):
    code = "report_already_exists"
    message = "Ya hay un borrador de esta semana. Pide sustituirlo si quieres generarlo de nuevo."


class ReportNotDraft(WeeklyReportError):
    code = "report_not_draft"
    message = "El reporte de esta semana ya no es un borrador y no se puede volver a generar."


class GenerationInProgress(WeeklyReportError):
    code = "generation_in_progress"
    message = "El reporte de esta semana ya se está generando. Espera unos minutos."


class NoActiveProjects(WeeklyReportError):
    code = "no_active_projects"
    message = "No hay proyectos en marcha sobre los que hacer el reporte."


class AiNotConfigured(WeeklyReportError):
    code = "ai_not_configured"
    message = "La generación del reporte con IA no está configurada."


class AiUnavailable(WeeklyReportError):
    code = "ai_unavailable"
    message = "El servicio de IA no ha respondido. Inténtalo de nuevo más tarde."


class DraftNotAccepted(WeeklyReportError):
    code = "draft_rejected"
    message = "El borrador recibido no ha pasado las comprobaciones y no se ha guardado."
