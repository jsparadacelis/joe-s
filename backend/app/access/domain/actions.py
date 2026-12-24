"""Everything a person can ask the platform to do. Only `READ` leaves the state untouched."""

from __future__ import annotations

from enum import Enum


class Action(str, Enum):
    PROMOTE = "promote"
    APPROVE_DELIVERABLE = "approve_deliverable"
    EDIT_DELIVERABLE = "edit_deliverable"
    APPROVE_DOCUMENT = "approve_document"
    ISSUE_DOCUMENT = "issue_document"
    RECORD_CHANGE_DECISION = "record_change_decision"
    PAUSE = "pause"
    RESUME = "resume"
    MANAGE_PROJECT_MEMBERS = "manage_project_members"
    MANAGE_STUDY_MEMBERS = "manage_study_members"
    EDIT_SETTINGS = "edit_settings"
    SCORE = "score"
    CREATE_OPPORTUNITY = "create_opportunity"
    EDIT_NEXT_MILESTONE = "edit_next_milestone"
    EDIT_PROJECT = "edit_project"
    EDIT_WIP_LIMIT = "edit_wip_limit"
    EXPORT_STUDY = "export_study"
    MANAGE_WEEKLY_REPORT = "manage_weekly_report"
    READ = "read"
