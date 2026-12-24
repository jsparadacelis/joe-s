/**
 * RGB-40 · API JSON of tasks, commitments and the board, as `/api/projects/{code}/tasks` returns them
 * (`backend/app/api/task_routes.py`). Fictitious data only (ejemplo.example emails, invented texts).
 * Use `task({...})`, `taskCommitment({...})`, `pendingCause({...})` and `board({...})` to derive more.
 *
 * Expects from `@/lib/tasks` the types `Task`, `TaskBoard`, `TaskAction`, `TaskCommitment`,
 * `TaskPermissions`, `PendingCause`.
 */
import type { Member } from "@/lib/members";
import type { PendingCause, Task, TaskAction, TaskBoard, TaskCommitment, TaskPermissions } from "@/lib/tasks";

/** The server's valid transitions by status (`allowed_transitions` in `tasks/domain/task.py`). */
function validActionsOf(status: Task["status"]): TaskAction[] {
  if (status === "todo") return ["start", "discard"];
  if (status === "in_progress") return ["finish", "return", "discard"];
  if (status === "done") return ["reopen"];
  return [];
}

export function task(overrides: Partial<Task> = {}): Task {
  const status = overrides.status ?? "todo";
  const phase = overrides.phase ?? 3;
  const permissions: TaskPermissions = {
    can_edit: status === "todo" || status === "in_progress",
    actions: validActionsOf(status),
    can_commit_weeks: status === "todo" || status === "in_progress" ? ["2026-12-21", "2026-12-28"] : [],
    ...overrides.permissions,
  };
  return {
    id: "TSK-EJ-001",
    project_id: "PRJ-EJ-001",
    phase,
    title: "Revisar la memoria del proyecto (ejemplo)",
    assignee_id: "MEM-EJ-001",
    status,
    discard_reason: null,
    completed_on: status === "done" ? "2026-12-22" : null,
    created_by: "usuario-ejemplo",
    version: 1,
    commitments: [],
    ...overrides,
    permissions,
  };
}

export function taskCommitment(overrides: Partial<TaskCommitment> = {}): TaskCommitment {
  return {
    week_start: "2026-12-21",
    fulfilled: false,
    miss_cause: null,
    permissions: { can_withdraw: true, can_record_cause: false },
    ...overrides,
  };
}

export function pendingCause(overrides: Partial<PendingCause> = {}): PendingCause {
  return {
    id: "CMT-EJ-001",
    project_id: "PRJ-EJ-001",
    task_id: "TSK-EJ-003",
    week_start: "2026-12-14",
    committed_by: "usuario-ejemplo",
    committed_at: "2026-12-14T09:00:00+00:00",
    withdrawn_at: null,
    miss_cause: null,
    cause_recorded_by: null,
    cause_recorded_at: null,
    version: 1,
    active: true,
    fulfilled: false,
    task_title: "Dibujar las plantas del anteproyecto (ejemplo)",
    task_phase: 3,
    task_status: "in_progress",
    can_record_cause: true,
    ...overrides,
  };
}

export function board(overrides: Partial<TaskBoard> = {}): TaskBoard {
  return {
    phase: 3,
    current_phase: 3,
    week_start: "2026-12-21",
    wip_limit: 4,
    over_limit: false,
    columns: { todo: [], in_progress: [], done_this_week: [] },
    commitment: { total: 0, fulfilled: 0 },
    pending_causes: [],
    permissions: { can_edit: true, can_edit_wip_limit: true },
    ...overrides,
  };
}

export const TASK_MEMBERS: Member[] = [
  { id: "MEM-EJ-001", email: "arquitecta@ejemplo.example", role: "architect", qualifications: [], status: "active" },
  { id: "MEM-EJ-002", email: "tecnico@ejemplo.example", role: "technical_lead", qualifications: [], status: "active" },
  { id: "MEM-EJ-003", email: "antigua@ejemplo.example", role: "architect", qualifications: [], status: "revoked" },
];

export const TODO_TASK = task({ id: "TSK-EJ-001" });

export const IN_PROGRESS_TASK = task({
  id: "TSK-EJ-002",
  title: "Dibujar las plantas del anteproyecto (ejemplo)",
  status: "in_progress",
  assignee_id: "MEM-EJ-002",
});

export const DONE_TASK = task({
  id: "TSK-EJ-003",
  title: "Enviar el contrato firmado (ejemplo)",
  status: "done",
  completed_on: "2026-12-22",
  version: 2,
});
