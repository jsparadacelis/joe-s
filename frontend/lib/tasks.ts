/**
 * Tasks, weekly commitments and the WIP limit of a project (RGB-40): client of
 * `/api/projects/{code}/tasks` and `/wip-limit`. The server decides permissions, allowed actions,
 * committable weeks, withdrawals and miss causes; this module types the contract, checks the shape of
 * the answers, names things in Spanish, formats the week without using the browser's timezone and
 * mirrors the server validation so a mistake shows next to the field. It also holds an in-memory
 * simulated API for the fictitious `PRY-EJ-*` samples. No AI path exists here.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { fetchMembers, type Member } from "@/lib/members";
import { PHASES } from "@/lib/phases";
import { isSampleProject } from "@/lib/projects";

export type TaskStatus = "todo" | "in_progress" | "done" | "discarded";
export type TaskAction = "start" | "finish" | "return" | "reopen" | "discard";

export const TASK_STATUSES: readonly TaskStatus[] = ["todo", "in_progress", "done", "discarded"];
export const TASK_ACTIONS: readonly TaskAction[] = ["start", "finish", "return", "reopen", "discard"];

export const STATUS_LABELS: Record<TaskStatus, string> = {
  todo: "Por hacer",
  in_progress: "En curso",
  done: "Hecha",
  discarded: "Descartada",
};

export const ACTION_LABELS: Record<TaskAction, string> = {
  start: "Empezar",
  finish: "Hecho",
  return: "Volver a por hacer",
  reopen: "Reabrir",
  discard: "Descartar",
};

export interface TaskPermissions {
  can_edit: boolean;
  actions: TaskAction[];
  can_commit_weeks: string[];
}

export interface TaskCommitment {
  week_start: string;
  fulfilled: boolean;
  miss_cause: string | null;
  permissions: { can_withdraw: boolean; can_record_cause: boolean };
}

export interface Task {
  id: string;
  project_id: string;
  phase: number;
  title: string;
  assignee_id: string | null;
  status: TaskStatus;
  discard_reason: string | null;
  completed_on: string | null;
  created_by: string;
  version: number;
  permissions: TaskPermissions;
  commitments: TaskCommitment[];
}

export interface CommitmentRecord {
  id: string;
  project_id: string;
  task_id: string;
  week_start: string;
  committed_by: string;
  committed_at: string;
  withdrawn_at: string | null;
  miss_cause: string | null;
  cause_recorded_by: string | null;
  cause_recorded_at: string | null;
  version: number;
  active: boolean;
  fulfilled: boolean;
  task_title: string;
  task_phase: number;
  task_status: TaskStatus;
  can_record_cause: boolean;
}

export type PendingCause = CommitmentRecord;

export interface TaskBoard {
  phase: number;
  current_phase: number;
  week_start: string;
  wip_limit: number;
  over_limit: boolean;
  columns: { todo: Task[]; in_progress: Task[]; done_this_week: Task[] };
  commitment: { total: number; fulfilled: number };
  pending_causes: PendingCause[];
  permissions: { can_edit: boolean; can_edit_wip_limit: boolean };
}

export interface TaskInput {
  title: string;
  assignee_id?: string | null;
}

export type TaskChanges = Partial<{ title: string; assignee_id: string | null }>;

export interface TaskTransitionInput {
  action: TaskAction;
  reason?: string;
}

// --- Labels, dates and texts ---

/** A phase with its number and name: «3 · Anteproyecto». */
export function phaseLabel(phase: number): string {
  const found = PHASES.find((p) => p.id === phase);
  return found ? `${found.id} · ${found.name}` : `Fase ${phase}`;
}

/** Accessible name of an action button, always naming the task. */
export function actionAriaLabel(action: TaskAction, title: string): string {
  const verb: Record<TaskAction, string> = {
    start: "Empezar",
    finish: "Marcar como hecha",
    return: "Volver a por hacer",
    reopen: "Reabrir",
    discard: "Descartar",
  };
  return `${verb[action]} la tarea «${title}»`;
}

/** AAAA-MM-DD shifted by whole UTC days, independent of the browser's timezone. */
export function addDaysIso(iso: string, days: number): string {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day + days));
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
}

const MONTHS = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "septiembre",
  "octubre",
  "noviembre",
  "diciembre",
];

function isoParts(iso: string): [number, number, number] {
  const [year, month, day] = iso.split("-").map(Number);
  return [day, month, year];
}

/** «Semana del 21 al 27 de diciembre» from week_start, always in UTC (never the browser's zone). */
export function weekRangeLabel(weekStart: string): string {
  const end = addDaysIso(weekStart, 6);
  const [startDay, startMonth, startYear] = isoParts(weekStart);
  const [endDay, endMonth, endYear] = isoParts(end);
  if (startYear === endYear && startMonth === endMonth) {
    return `Semana del ${startDay} al ${endDay} de ${MONTHS[startMonth - 1]}`;
  }
  if (startYear === endYear) {
    return `Semana del ${startDay} de ${MONTHS[startMonth - 1]} al ${endDay} de ${MONTHS[endMonth - 1]}`;
  }
  return `Semana del ${startDay} de ${MONTHS[startMonth - 1]} de ${startYear} al ${endDay} de ${MONTHS[endMonth - 1]} de ${endYear}`;
}

export function commitmentSummary(commitment: { total: number; fulfilled: number }): string {
  return `Compromiso: ${commitment.total} tareas · cumplidas ${commitment.fulfilled} · lo no cumplido se registra con su causa desde el viernes`;
}

/** «comprometida» for the board's current week, «comprometida la próxima semana» for the next one. */
export function commitmentLabel(weekStart: string, boardWeek: string): string {
  if (weekStart === boardWeek) return "comprometida";
  if (weekStart === addDaysIso(boardWeek, 7)) return "comprometida la próxima semana";
  return "comprometida";
}

/** The assignee as the member's email, «Sin responsable» when null or «Persona desconocida» when unknown. */
export function assigneeLabel(assigneeId: string | null, members: readonly Member[]): string {
  if (assigneeId === null) return "Sin responsable";
  return members.find((m) => m.id === assigneeId)?.email ?? "Persona desconocida";
}

// --- Client validation (mirrors the server; the server rules) ---

const TITLE_LIMIT = 300;
const REASON_LIMIT = 1000;
const CAUSE_LIMIT = 1000;
const WIP_MIN = 1;
const WIP_MAX = 20;
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
const length = (text: string) => Array.from(text).length;

function textProblem(draft: string, required: string | null, limit: number, label: string): string | null {
  const text = draft.trim();
  if (text === "") return required;
  if (UNSTORABLE.test(text)) return `El texto de ${label} contiene caracteres no válidos.`;
  return length(text) > limit ? `Admite como máximo ${limit} caracteres.` : null;
}

export const validateTaskTitle = (draft: string) =>
  textProblem(draft, "El título es obligatorio.", TITLE_LIMIT, "el título");
export const validateDiscardReason = (draft: string) =>
  textProblem(draft, "El motivo es obligatorio.", REASON_LIMIT, "el motivo");
export const validateMissCause = (draft: string) =>
  textProblem(draft, "El motivo de incumplimiento es obligatorio.", CAUSE_LIMIT, "el motivo de incumplimiento");
export const validateWipLimit = (draft: string): string | null => {
  const text = draft.trim();
  if (!/^\d+$/.test(text) || Number(text) < WIP_MIN || Number(text) > WIP_MAX) {
    return `Debe ser un número entero entre ${WIP_MIN} y ${WIP_MAX}.`;
  }
  return null;
};

// --- Shape of the answers ---

const INVALID_TASKS = "La respuesta de las tareas no es válida. Inténtalo de nuevo.";
const invalidTasks = () => new ApiError(200, "invalid_tasks_response", INVALID_TASKS);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isNullableString = (value: unknown) => value === null || typeof value === "string";
const isOneOf = <T extends string>(options: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (options as readonly string[]).includes(value);

function isTaskCommitment(body: unknown): body is TaskCommitment {
  if (!isObject(body) || typeof body.week_start !== "string") return false;
  if (typeof body.fulfilled !== "boolean" || !isNullableString(body.miss_cause)) return false;
  const { permissions } = body;
  return (
    isObject(permissions) &&
    typeof permissions.can_withdraw === "boolean" &&
    typeof permissions.can_record_cause === "boolean"
  );
}

function isTask(body: unknown): body is Task {
  if (!isObject(body)) return false;
  if (typeof body.id !== "string" || typeof body.project_id !== "string" || typeof body.phase !== "number") return false;
  if (typeof body.title !== "string" || !isNullableString(body.assignee_id)) return false;
  if (!isOneOf(TASK_STATUSES, body.status) || !isNullableString(body.discard_reason)) return false;
  if (!isNullableString(body.completed_on) || typeof body.created_by !== "string" || typeof body.version !== "number") {
    return false;
  }
  const { permissions, commitments } = body;
  if (!isObject(permissions) || typeof permissions.can_edit !== "boolean") return false;
  if (!Array.isArray(permissions.actions) || !permissions.actions.every((a) => isOneOf(TASK_ACTIONS, a))) return false;
  if (!Array.isArray(permissions.can_commit_weeks) || !permissions.can_commit_weeks.every((w) => typeof w === "string")) {
    return false;
  }
  return Array.isArray(commitments) && commitments.every(isTaskCommitment);
}

function isCommitmentRecord(body: unknown): body is CommitmentRecord {
  if (!isObject(body)) return false;
  for (const key of ["id", "project_id", "task_id", "week_start", "committed_by", "committed_at"]) {
    if (typeof body[key] !== "string") return false;
  }
  for (const key of ["withdrawn_at", "miss_cause", "cause_recorded_by", "cause_recorded_at"]) {
    if (!isNullableString(body[key])) return false;
  }
  if (typeof body.version !== "number" || typeof body.active !== "boolean" || typeof body.fulfilled !== "boolean") {
    return false;
  }
  if (typeof body.task_title !== "string" || typeof body.task_phase !== "number") return false;
  if (!isOneOf(TASK_STATUSES, body.task_status) || typeof body.can_record_cause !== "boolean") return false;
  return true;
}

function isBoard(body: unknown): body is TaskBoard {
  if (!isObject(body)) return false;
  if (typeof body.phase !== "number" || typeof body.current_phase !== "number" || typeof body.week_start !== "string") {
    return false;
  }
  if (typeof body.wip_limit !== "number" || typeof body.over_limit !== "boolean") return false;
  const { columns, commitment, pending_causes, permissions } = body;
  if (!isObject(columns)) return false;
  for (const key of ["todo", "in_progress", "done_this_week"] as const) {
    if (!Array.isArray(columns[key]) || !columns[key].every(isTask)) return false;
  }
  if (!isObject(commitment) || typeof commitment.total !== "number" || typeof commitment.fulfilled !== "number") {
    return false;
  }
  if (!Array.isArray(pending_causes) || !pending_causes.every(isCommitmentRecord)) return false;
  return (
    isObject(permissions) &&
    typeof permissions.can_edit === "boolean" &&
    typeof permissions.can_edit_wip_limit === "boolean"
  );
}

function checkedBoard(body: unknown): TaskBoard {
  if (!isBoard(body)) throw invalidTasks();
  return body;
}

function checkedTask(body: unknown): Task {
  if (!isTask(body)) throw invalidTasks();
  return body;
}

function checkedCommitment(body: unknown): CommitmentRecord {
  if (!isCommitmentRecord(body)) throw invalidTasks();
  return body;
}

// --- HTTP ---

const tasksPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/tasks`;
const taskPath = (code: string, id: string) => `${tasksPath(code)}/${encodeURIComponent(id)}`;
const commitmentPath = (code: string, id: string, weekStart: string) =>
  `${taskPath(code, id)}/commitments/${encodeURIComponent(weekStart)}`;
const wipPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/wip-limit`;

export async function fetchBoard(code: string, phase?: number, request: ApiRequest = defaultRequest): Promise<TaskBoard> {
  const query = phase === undefined ? "" : `?phase=${phase}`;
  const body = await request<unknown>(`${tasksPath(code)}${query}`, { method: "GET" });
  return checkedBoard(body);
}

export async function createTask(code: string, input: TaskInput, request: ApiRequest = defaultRequest): Promise<Task> {
  const body: Record<string, unknown> = { title: input.title };
  if (input.assignee_id !== undefined && input.assignee_id !== null) body.assignee_id = input.assignee_id;
  return checkedTask(await request<unknown>(tasksPath(code), { method: "POST", body }));
}

export async function editTask(
  code: string,
  id: string,
  changes: TaskChanges,
  request: ApiRequest = defaultRequest,
): Promise<Task> {
  return checkedTask(await request<unknown>(taskPath(code, id), { method: "PATCH", body: changes }));
}

export async function transitionTask(
  code: string,
  id: string,
  transition: TaskTransitionInput,
  request: ApiRequest = defaultRequest,
): Promise<Task> {
  const body: Record<string, unknown> = { action: transition.action };
  if (transition.reason !== undefined) body.reason = transition.reason;
  return checkedTask(await request<unknown>(`${taskPath(code, id)}/transitions`, { method: "POST", body }));
}

export async function commitTask(
  code: string,
  id: string,
  weekStart: string,
  request: ApiRequest = defaultRequest,
): Promise<CommitmentRecord> {
  return checkedCommitment(await request<unknown>(commitmentPath(code, id, weekStart), { method: "PUT" }));
}

export async function withdrawCommitment(
  code: string,
  id: string,
  weekStart: string,
  request: ApiRequest = defaultRequest,
): Promise<CommitmentRecord> {
  return checkedCommitment(await request<unknown>(commitmentPath(code, id, weekStart), { method: "DELETE" }));
}

export async function recordMissCause(
  code: string,
  id: string,
  weekStart: string,
  cause: string,
  request: ApiRequest = defaultRequest,
): Promise<CommitmentRecord> {
  return checkedCommitment(
    await request<unknown>(`${commitmentPath(code, id, weekStart)}/miss-cause`, { method: "PUT", body: { cause } }),
  );
}

export async function editWipLimit(code: string, limit: number, request: ApiRequest = defaultRequest): Promise<number> {
  const body = await request<unknown>(wipPath(code), { method: "PUT", body: { limit } });
  if (!isObject(body) || typeof body.wip_limit !== "number") throw invalidTasks();
  return body.wip_limit;
}

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface TasksApi {
  board(code: string, phase?: number): Promise<TaskBoard>;
  create(code: string, input: TaskInput): Promise<Task>;
  edit(code: string, id: string, changes: TaskChanges): Promise<Task>;
  transition(code: string, id: string, transition: TaskTransitionInput): Promise<Task>;
  commit(code: string, id: string, weekStart: string): Promise<CommitmentRecord>;
  withdraw(code: string, id: string, weekStart: string): Promise<CommitmentRecord>;
  recordCause(code: string, id: string, weekStart: string, cause: string): Promise<CommitmentRecord>;
  setWipLimit(code: string, limit: number): Promise<number>;
  members(): Promise<Member[]>;
}

export function createTasksApi(request: ApiRequest = defaultRequest): TasksApi {
  return {
    board: (code, phase) => fetchBoard(code, phase, request),
    create: (code, input) => createTask(code, input, request),
    edit: (code, id, changes) => editTask(code, id, changes, request),
    transition: (code, id, transition) => transitionTask(code, id, transition, request),
    commit: (code, id, weekStart) => commitTask(code, id, weekStart, request),
    withdraw: (code, id, weekStart) => withdrawCommitment(code, id, weekStart, request),
    recordCause: (code, id, weekStart, cause) => recordMissCause(code, id, weekStart, cause, request),
    setWipLimit: (code, limit) => editWipLimit(code, limit, request),
    members: () => fetchMembers(request),
  };
}

// --- Simulated API for the fictitious PRY-EJ-* samples ---

const SAMPLE_USER = "usuario-ejemplo";
const READ_ONLY_SAMPLE = "PRY-EJ-002";

const SAMPLE_MEMBERS: Member[] = [
  { id: "MEM-EJ-001", email: "arquitecta@ejemplo.example", role: "architect", qualifications: [], status: "active" },
  { id: "MEM-EJ-002", email: "tecnico@ejemplo.example", role: "technical_lead", qualifications: [], status: "active" },
  { id: "MEM-EJ-003", email: "antigua@ejemplo.example", role: "architect", qualifications: [], status: "revoked" },
];

type SampleInfo = { currentPhase: number; wipLimit: number; editable: boolean };

const SAMPLE_INFO: Record<string, SampleInfo> = {
  "PRY-EJ-001": { currentPhase: 3, wipLimit: 4, editable: true },
  [READ_ONLY_SAMPLE]: { currentPhase: 0, wipLimit: 4, editable: false },
  "PRY-EJ-003": { currentPhase: 6, wipLimit: 4, editable: true },
  "PRY-EJ-004": { currentPhase: 2, wipLimit: 4, editable: true },
  "PRY-EJ-005": { currentPhase: 5, wipLimit: 4, editable: true },
  "PRY-EJ-006": { currentPhase: 4, wipLimit: 4, editable: true },
  "PRY-EJ-007": { currentPhase: 0, wipLimit: 4, editable: true },
};

type StoredTask = Omit<Task, "permissions" | "commitments">;
type StoredCommitment = Omit<CommitmentRecord, "active" | "fulfilled" | "task_title" | "task_phase" | "task_status" | "can_record_cause">;

type SampleProject = {
  info: SampleInfo;
  tasks: StoredTask[];
  commitments: StoredCommitment[];
};

const FIELD_LABELS: Record<string, string> = {
  fields: "Cambios",
  phase: "Fase",
  title: "Título",
  assignee_id: "Persona asignada",
  reason: "Motivo",
  week_start: "Semana",
  cause: "Motivo de incumplimiento",
  limit: "Límite WIP",
};

const TRANSITION_VERBS: Record<string, string> = {
  start: "iniciar",
  finish: "terminar",
  return: "devolver a por hacer",
  reopen: "reabrir",
  discard: "descartar",
};

const fieldError = (field: string, reason: string) =>
  new ApiError(422, "invalid_field", `El campo «${FIELD_LABELS[field] ?? field}» no es válido: ${reason}.`, field);

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

function requiredText(field: string, value: unknown, limit: number): string {
  if (typeof value !== "string" || value.trim() === "") throw fieldError(field, "es obligatorio");
  const text = value.trim();
  if (UNSTORABLE.test(text)) throw fieldError(field, "contiene caracteres no permitidos");
  if (length(text) > limit) throw fieldError(field, `admite como máximo ${limit} caracteres`);
  return text;
}

function isIsoDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value.trim())) return false;
  const [year, month, day] = value.trim().split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function weekStartOf(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  const offset = (date.getUTCDay() + 6) % 7;
  return addDaysIso(iso, -offset);
}

function parseWeekStart(value: unknown): string {
  if (!isIsoDate(value)) throw fieldError("week_start", "debe ser una fecha con formato AAAA-MM-DD");
  const week = value.trim();
  if (weekStartOf(week) !== week) throw fieldError("week_start", "debe ser un lunes");
  return week;
}

function seedProject(code: string, today: string): SampleProject {
  const info = SAMPLE_INFO[code];
  const projectId = "PRJ-EJ-001";
  const currentWeek = weekStartOf(today);
  const nextWeek = addDaysIso(currentWeek, 7);
  const previousWeek = addDaysIso(currentWeek, -7);
  const tasks: StoredTask[] = [];
  const commitments: StoredCommitment[] = [];

  const addTask = (id: string, phase: number, title: string, assignee: string | null, status: TaskStatus, completed: string | null = null) => {
    const task: StoredTask = {
      id,
      project_id: projectId,
      phase,
      title,
      assignee_id: assignee,
      status,
      discard_reason: null,
      completed_on: completed,
      created_by: SAMPLE_USER,
      version: 1,
    };
    tasks.push(task);
    return task;
  };
  const addCommitment = (id: string, taskId: string, weekStart: string, overrides: Partial<StoredCommitment> = {}) => {
    const commitment: StoredCommitment = {
      id,
      project_id: projectId,
      task_id: taskId,
      week_start: weekStart,
      committed_by: SAMPLE_USER,
      committed_at: `${weekStart}T09:00:00+00:00`,
      withdrawn_at: null,
      miss_cause: null,
      cause_recorded_by: null,
      cause_recorded_at: null,
      version: 1,
      ...overrides,
    };
    commitments.push(commitment);
    return commitment;
  };

  if (code === "PRY-EJ-001") {
    addTask("TSK-EJ-001", 3, "Revisar la memoria del proyecto (ejemplo)", "MEM-EJ-001", "todo");
    addTask("TSK-EJ-002", 3, "Dibujar las plantas del anteproyecto (ejemplo)", "MEM-EJ-002", "in_progress");
    addTask("TSK-EJ-003", 3, "Preparar la memoria constructiva (ejemplo)", null, "in_progress");
    addTask("TSK-EJ-004", 3, "Enviar el contrato firmado (ejemplo)", "MEM-EJ-001", "done", currentWeek);
    addTask("TSK-EJ-005", 3, "Pedir las fichas urbanísticas (ejemplo)", "MEM-EJ-002", "todo");
    addTask("TSK-EJ-006", 3, "Cerrar el levantamiento topográfico (ejemplo)", "MEM-EJ-002", "in_progress");
    addTask("TSK-EJ-101", 2, "Recopilar datos del solar (ejemplo)", "MEM-EJ-001", "in_progress");
    addCommitment("CMT-EJ-101", "TSK-EJ-001", currentWeek);
    addCommitment("CMT-EJ-102", "TSK-EJ-002", nextWeek);
    addCommitment("CMT-EJ-103", "TSK-EJ-004", currentWeek);
    addCommitment("CMT-EJ-104", "TSK-EJ-006", previousWeek);
  } else if (code === READ_ONLY_SAMPLE) {
    addTask("TSK-EJ-201", 0, "Revisar el estado del local (ejemplo)", "MEM-EJ-001", "todo");
    addTask("TSK-EJ-202", 0, "Medir el escaparate (ejemplo)", "MEM-EJ-002", "in_progress");
    addTask("TSK-EJ-203", 0, "Solicitar la licencia de actividad (ejemplo)", null, "todo");
    addCommitment("CMT-EJ-201", "TSK-EJ-201", currentWeek);
    addCommitment("CMT-EJ-202", "TSK-EJ-203", previousWeek);
  } else if (code === "PRY-EJ-003") {
    addTask("TSK-EJ-301", 6, "Revisar el plan de obra (ejemplo)", "MEM-EJ-001", "in_progress");
    addTask("TSK-EJ-302", 6, "Controlar el hormigonado (ejemplo)", "MEM-EJ-002", "in_progress");
    addTask("TSK-EJ-303", 6, "Registrar la entrega de material (ejemplo)", null, "in_progress");
    addTask("TSK-EJ-304", 6, "Coordinar la grúa (ejemplo)", "MEM-EJ-001", "in_progress");
    addTask("TSK-EJ-305", 6, "Revisar la seguridad de la obra (ejemplo)", "MEM-EJ-002", "in_progress");
    addTask("TSK-EJ-306", 6, "Pedir el certificado de los materiales (ejemplo)", null, "todo");
    addTask("TSK-EJ-307", 6, "Confirmar la visita de obra (ejemplo)", "MEM-EJ-001", "done", currentWeek);
  }
  return { info, tasks, commitments };
}

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server and
 * never the network. Each call gives a fresh state; `today` is the studio day (AAAA-MM-DD).
 */
export function createSampleTasksApi({ today = localToday() }: { today?: string } = {}): TasksApi {
  const projects = new Map<string, SampleProject>();
  let sequence = 0;

  const known = (code: string) => {
    if (!Object.hasOwn(SAMPLE_INFO, code)) {
      throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    }
    if (!projects.has(code)) projects.set(code, seedProject(code, today));
    return projects.get(code)!;
  };
  const checkEditor = (project: SampleProject) => {
    if (!project.info.editable) {
      throw new ApiError(
        403,
        "forbidden",
        "No tienes permiso para modificar las tareas ni los compromisos de este proyecto. Pueden hacerlo: Socio, Director, Director de proyecto.",
      );
    }
  };
  const currentWeek = weekStartOf(today);
  const nextWeek = addDaysIso(currentWeek, 7);
  const canWithdraw = (week: string) => today < addDaysIso(week, 4);
  const canRecordCause = (week: string) => today >= addDaysIso(week, 4);
  const fulfilledBy = (task: StoredTask, week: string) =>
    task.completed_on !== null && task.completed_on <= addDaysIso(week, 6);
  const sameWeek = (a: string, b: string) => weekStartOf(a) === weekStartOf(b);

  const findTask = (project: SampleProject, id: string) => {
    const found = project.tasks.find((t) => t.id === id);
    if (!found) throw new ApiError(404, "task_not_found", "No existe la tarea indicada en este proyecto.");
    return found;
  };

  const taskJson = (project: SampleProject, task: StoredTask): Task => {
    const editable = project.info.editable;
    const currentPhase = project.info.currentPhase;
    const inCurrentPhase = editable && task.phase === currentPhase;
    let actions: TaskAction[] = [];
    if (inCurrentPhase) {
      if (task.status === "todo") actions = ["start", "discard"];
      else if (task.status === "in_progress") actions = ["finish", "return", "discard"];
      else if (task.status === "done" && task.completed_on !== null && sameWeek(task.completed_on, today)) {
        actions = ["reopen"];
      }
    }
    const activeForTask = project.commitments.filter(
      (c) => c.task_id === task.id && c.withdrawn_at === null && (c.week_start === currentWeek || c.week_start === nextWeek),
    );
    const committedWeeks = new Set(activeForTask.map((c) => c.week_start));
    const canCommitWeeks =
      inCurrentPhase && (task.status === "todo" || task.status === "in_progress")
        ? [currentWeek, nextWeek].filter((week) => !committedWeeks.has(week))
        : [];
    const commitments: TaskCommitment[] = activeForTask
      .slice()
      .sort((a, b) => a.week_start.localeCompare(b.week_start) || a.id.localeCompare(b.id))
      .map((c) => {
        const fulfilled = fulfilledBy(task, c.week_start);
        return {
          week_start: c.week_start,
          fulfilled,
          miss_cause: c.miss_cause,
          permissions: {
            can_withdraw: editable && canWithdraw(c.week_start),
            can_record_cause: editable && canRecordCause(c.week_start) && !fulfilled,
          },
        };
      });
    return {
      ...copy(task),
      permissions: {
        can_edit: inCurrentPhase && (task.status === "todo" || task.status === "in_progress"),
        actions,
        can_commit_weeks: canCommitWeeks,
      },
      commitments,
    };
  };

  const commitmentJson = (project: SampleProject, stored: StoredCommitment, task: StoredTask): CommitmentRecord => {
    const fulfilled = fulfilledBy(task, stored.week_start);
    return {
      ...copy(stored),
      active: stored.withdrawn_at === null,
      fulfilled,
      task_title: task.title,
      task_phase: task.phase,
      task_status: task.status,
      can_record_cause:
        project.info.editable &&
        stored.withdrawn_at === null &&
        canRecordCause(stored.week_start) &&
        !fulfilled,
    };
  };

  const boardOf = (project: SampleProject, requestedPhase?: number): TaskBoard => {
    if (
      requestedPhase !== undefined &&
      (typeof requestedPhase !== "number" || !Number.isInteger(requestedPhase) || requestedPhase < 0 || requestedPhase > 7)
    ) {
      throw fieldError("phase", "debe ser un número entero entre 0 y 7");
    }
    const target = requestedPhase ?? project.info.currentPhase;
    const visible = target > project.info.currentPhase ? [] : project.tasks.filter((t) => t.phase === target);
    const weekEnd = addDaysIso(currentWeek, 6);
    const todo = visible.filter((t) => t.status === "todo").map((t) => taskJson(project, t));
    const inProgress = visible.filter((t) => t.status === "in_progress").map((t) => taskJson(project, t));
    const doneThisWeek = visible
      .filter((t) => t.status === "done" && t.completed_on !== null && currentWeek <= t.completed_on && t.completed_on <= weekEnd)
      .map((t) => taskJson(project, t));
    const visibleIds = new Set(visible.map((t) => t.id));
    const weekCommitments = project.commitments.filter(
      (c) => c.withdrawn_at === null && c.week_start === currentWeek && visibleIds.has(c.task_id),
    );
    const fulfilled = weekCommitments.filter((c) => {
      const task = project.tasks.find((t) => t.id === c.task_id);
      return task ? fulfilledBy(task, c.week_start) : false;
    }).length;
    const pending = project.commitments
      .filter((c) => {
        if (c.withdrawn_at !== null || c.miss_cause !== null) return false;
        if (!canRecordCause(c.week_start)) return false;
        const task = project.tasks.find((t) => t.id === c.task_id);
        return Boolean(task && !fulfilledBy(task, c.week_start));
      })
      .map((c) => ({ commitment: c, task: project.tasks.find((t) => t.id === c.task_id)! }))
      .sort(
        (a, b) =>
          a.commitment.week_start.localeCompare(b.commitment.week_start) ||
          a.commitment.task_id.localeCompare(b.commitment.task_id) ||
          a.commitment.id.localeCompare(b.commitment.id),
      )
      .map(({ commitment, task }) => commitmentJson(project, commitment, task));
    const inProgressCount = project.tasks.filter(
      (t) => t.phase === project.info.currentPhase && t.status === "in_progress",
    ).length;
    return {
      phase: target,
      current_phase: project.info.currentPhase,
      week_start: currentWeek,
      wip_limit: project.info.wipLimit,
      over_limit: target === project.info.currentPhase && inProgressCount > project.info.wipLimit,
      columns: { todo, in_progress: inProgress, done_this_week: doneThisWeek },
      commitment: { total: weekCommitments.length, fulfilled },
      pending_causes: pending,
      permissions: {
        can_edit: project.info.editable && target === project.info.currentPhase,
        can_edit_wip_limit: project.info.editable,
      },
    };
  };

  const weekRangeError = (week: string) =>
    week !== currentWeek && week !== nextWeek
      ? fieldError("week_start", "solo puede comprometerse la semana actual o la siguiente")
      : null;

  return {
    board: async (code, phase) => boardOf(known(code), phase),

    create: async (code, input) => {
      const project = known(code);
      checkEditor(project);
      if (!isObject(input)) throw fieldError("fields", "debe ser un objeto con los datos de la tarea");
      const title = requiredText("title", input.title, TITLE_LIMIT);
      let assigneeId: string | null = null;
      if (input.assignee_id !== undefined && input.assignee_id !== null) {
        if (typeof input.assignee_id !== "string") throw fieldError("assignee_id", "debe ser un texto");
        const candidate = input.assignee_id.trim();
        if (candidate !== "") {
          if (!SAMPLE_MEMBERS.some((m) => m.id === candidate && m.status !== "revoked")) {
            throw fieldError("assignee_id", "debe ser un miembro no revocado del estudio");
          }
          assigneeId = candidate;
        }
      }
      const id = `TSK-EJ-9${String(++sequence).padStart(2, "0")}`;
      const task: StoredTask = {
        id,
        project_id: "PRJ-EJ-001",
        phase: project.info.currentPhase,
        title,
        assignee_id: assigneeId,
        status: "todo",
        discard_reason: null,
        completed_on: null,
        created_by: SAMPLE_USER,
        version: 1,
      };
      project.tasks.push(task);
      return taskJson(project, task);
    },

    edit: async (code, id, changes) => {
      const project = known(code);
      const task = findTask(project, id);
      checkEditor(project);
      if (task.phase !== project.info.currentPhase) {
        throw new ApiError(
          409,
          "task_read_only",
          "La tarea pertenece a una fase anterior del proyecto: solo se puede consultar.",
        );
      }
      if (task.status !== "todo" && task.status !== "in_progress") {
        throw new ApiError(
          409,
          "task_locked",
          "La tarea está terminada o descartada: no se puede editar. Reábrela en la misma semana si todavía se puede.",
        );
      }
      if (!isObject(changes) || Object.keys(changes).length === 0) throw fieldError("fields", "no hay cambios que guardar");
      for (const key of Object.keys(changes)) {
        if (key !== "title" && key !== "assignee_id") throw fieldError(key, "no existe o no se puede editar aquí");
      }
      const update: Partial<StoredTask> = {};
      if ("title" in changes) update.title = requiredText("title", changes.title, TITLE_LIMIT);
      if ("assignee_id" in changes) {
        const value = changes.assignee_id;
        if (value === null || value === undefined || (typeof value === "string" && value.trim() === "")) {
          update.assignee_id = null;
        } else if (typeof value !== "string") {
          throw fieldError("assignee_id", "debe ser un texto");
        } else {
          const candidate = value.trim();
          if (!SAMPLE_MEMBERS.some((m) => m.id === candidate && m.status !== "revoked")) {
            throw fieldError("assignee_id", "debe ser un miembro no revocado del estudio");
          }
          update.assignee_id = candidate;
        }
      }
      Object.assign(task, update, { version: task.version + 1 });
      return taskJson(project, task);
    },

    transition: async (code, id, { action, reason }) => {
      const project = known(code);
      const task = findTask(project, id);
      checkEditor(project);
      const allowed =
        task.status === "todo"
          ? ["start", "discard"]
          : task.status === "in_progress"
            ? ["finish", "return", "discard"]
            : task.status === "done" &&
                task.completed_on !== null &&
                sameWeek(task.completed_on, today)
              ? ["reopen"]
              : [];
      if (!isOneOf(TASK_ACTIONS, action) || !allowed.includes(action)) {
        const verb = TRANSITION_VERBS[action] ?? String(action);
        throw new ApiError(
          409,
          "invalid_transition",
          `No se puede ${verb} una tarea en estado «${STATUS_LABELS[task.status]}»: esa transición no está permitida.`,
        );
      }
      if (task.phase !== project.info.currentPhase) {
        throw new ApiError(
          409,
          "task_read_only",
          "La tarea pertenece a una fase anterior del proyecto: solo se puede consultar.",
        );
      }
      if (action === "start") {
        Object.assign(task, { status: "in_progress", version: task.version + 1 });
      } else if (action === "return") {
        Object.assign(task, { status: "todo", version: task.version + 1 });
      } else if (action === "finish") {
        Object.assign(task, { status: "done", completed_on: today, version: task.version + 1 });
      } else if (action === "reopen") {
        Object.assign(task, { status: "in_progress", completed_on: null, version: task.version + 1 });
      } else {
        const text = requiredText("reason", reason, REASON_LIMIT);
        Object.assign(task, { status: "discarded", discard_reason: text, version: task.version + 1 });
      }
      return taskJson(project, task);
    },

    commit: async (code, id, weekStart) => {
      const project = known(code);
      const task = findTask(project, id);
      checkEditor(project);
      const week = parseWeekStart(weekStart);
      const rangeError = weekRangeError(week);
      if (rangeError) throw rangeError;
      if (task.phase !== project.info.currentPhase) {
        throw new ApiError(
          409,
          "task_read_only",
          "La tarea pertenece a una fase anterior del proyecto: solo se puede consultar.",
        );
      }
      if (task.status !== "todo" && task.status !== "in_progress") {
        throw new ApiError(
          409,
          "task_not_committable",
          "Solo se pueden comprometer tareas pendientes o en curso; las terminadas y descartadas no.",
        );
      }
      const existing = project.commitments.find((c) => c.task_id === task.id && c.week_start === week);
      if (existing && existing.withdrawn_at === null) return commitmentJson(project, existing, task);
      if (existing) {
        Object.assign(existing, {
          committed_by: SAMPLE_USER,
          committed_at: `${today}T09:00:00+00:00`,
          withdrawn_at: null,
          miss_cause: null,
          cause_recorded_by: null,
          cause_recorded_at: null,
          version: existing.version + 1,
        });
        return commitmentJson(project, existing, task);
      }
      const idNumber = ++sequence;
      const stored: StoredCommitment = {
        id: `CMT-EJ-9${String(idNumber).padStart(2, "0")}`,
        project_id: "PRJ-EJ-001",
        task_id: task.id,
        week_start: week,
        committed_by: SAMPLE_USER,
        committed_at: `${today}T09:00:00+00:00`,
        withdrawn_at: null,
        miss_cause: null,
        cause_recorded_by: null,
        cause_recorded_at: null,
        version: 1,
      };
      project.commitments.push(stored);
      return commitmentJson(project, stored, task);
    },

    withdraw: async (code, id, weekStart) => {
      const project = known(code);
      const task = findTask(project, id);
      checkEditor(project);
      const week = parseWeekStart(weekStart);
      const existing = project.commitments.find((c) => c.task_id === task.id && c.week_start === week);
      if (!existing) {
        throw new ApiError(404, "commitment_not_found", "No existe el compromiso indicado para esa tarea y semana.");
      }
      if (existing.withdrawn_at !== null) {
        throw new ApiError(409, "commitment_not_active", "El compromiso está retirado: no está activo.");
      }
      if (!canWithdraw(week)) {
        throw new ApiError(
          409,
          "withdrawal_closed",
          "El compromiso ya no se puede retirar: solo hasta el jueves de su semana.",
        );
      }
      Object.assign(existing, { withdrawn_at: `${today}T09:00:00+00:00`, version: existing.version + 1 });
      return commitmentJson(project, existing, task);
    },

    recordCause: async (code, id, weekStart, cause) => {
      const project = known(code);
      const task = findTask(project, id);
      checkEditor(project);
      const week = parseWeekStart(weekStart);
      const existing = project.commitments.find((c) => c.task_id === task.id && c.week_start === week);
      if (!existing) {
        throw new ApiError(404, "commitment_not_found", "No existe el compromiso indicado para esa tarea y semana.");
      }
      if (existing.withdrawn_at !== null) {
        throw new ApiError(409, "commitment_not_active", "El compromiso está retirado: no está activo.");
      }
      if (!canRecordCause(week)) {
        throw new ApiError(
          409,
          "miss_cause_too_early",
          "El motivo de incumplimiento solo se puede registrar desde el viernes de la semana del compromiso.",
        );
      }
      if (fulfilledBy(task, week)) {
        throw new ApiError(
          409,
          "commitment_already_fulfilled",
          "El compromiso ya está cumplido: no admite motivo de incumplimiento.",
        );
      }
      const text = requiredText("cause", cause, CAUSE_LIMIT);
      Object.assign(existing, {
        miss_cause: text,
        cause_recorded_by: SAMPLE_USER,
        cause_recorded_at: `${today}T09:00:00+00:00`,
        version: existing.version + 1,
      });
      return commitmentJson(project, existing, task);
    },

    setWipLimit: async (code, limit) => {
      const project = known(code);
      checkEditor(project);
      if (typeof limit !== "number" || !Number.isInteger(limit) || limit < WIP_MIN || limit > WIP_MAX) {
        throw fieldError("limit", `debe ser un número entero entre ${WIP_MIN} y ${WIP_MAX}`);
      }
      project.info = { ...project.info, wipLimit: limit };
      return limit;
    },

    members: async () => copy(SAMPLE_MEMBERS),
  };
}

/** Today's local date as AAAA-MM-DD. */
export function localToday(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function tasksApiFor(code: string): TasksApi {
  return isSampleProject(code) ? createSampleTasksApi() : createTasksApi();
}
