/**
 * Municipal procedure of phase 4 (RGB-37): client of `/api/projects/{code}/municipal`. The server decides permissions,
 * transitions and what is valid; this module types the contract, checks the shape of the answers, names things in
 * Spanish and replicates the server validation so the person sees the mistake next to the field before sending. It
 * also holds a simulated API for the fictitious `PRY-EJ-*` samples. It is an internal record of milestones, not a
 * project state: no AI path exists here.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { isSampleProject } from "@/lib/projects";
import { todayIsoDate } from "@/lib/today";

export type MunicipalStatus = "presented" | "requirement" | "corrected" | "granted";
export type RequirementStatus = "open" | "corrected";
export type MunicipalAction = "require" | "grant" | "correct" | "toggle_task";

export const MUNICIPAL_STATUSES: readonly MunicipalStatus[] = ["presented", "requirement", "corrected", "granted"];
export const REQUIREMENT_STATUSES: readonly RequirementStatus[] = ["open", "corrected"];
export const MUNICIPAL_ACTIONS: readonly MunicipalAction[] = ["require", "grant", "correct", "toggle_task"];

export interface RequirementTask {
  id: string;
  description: string;
  done: boolean;
}

export interface Requirement {
  id: string;
  description: string;
  /** AAAA-MM-DD. */
  received_on: string;
  /** AAAA-MM-DD: deadline to correct. */
  due_on: string;
  status: RequirementStatus;
  completed_on: string | null;
  issued_deliverable_id: string;
  issued_version: number;
  correction_deliverable_id: string;
  correction_version: number;
  tasks: RequirementTask[];
}

/** Computed by the server; the front does not know roles. */
export interface MunicipalPermissions {
  can_edit_project: boolean;
  actions: MunicipalAction[];
}

export interface MunicipalProcedure {
  id: string;
  status: MunicipalStatus;
  presented_on: string;
  granted_on: string | null;
  license_conditions: string[];
  version: number;
  /** In chronological order. */
  requirements: Requirement[];
  /** While presented or corrected: the expected date of the authority's answer (its open wait pause). */
  expected_answer: string | null;
  permissions: MunicipalPermissions;
}

/** `GET .../municipal`: the procedure, or null before presenting it, and whether the person may present it. */
export interface MunicipalReading {
  procedure: MunicipalProcedure | null;
  can_present: boolean;
}

export interface RequirementInput {
  description: string;
  received_on: string;
  due_on: string;
  tasks: string[];
  /** An issued deliverable of the project; without it the server takes the latest issued one. */
  deliverable_id?: string;
}

// --- Labels and rules ---

export const STATUS_LABELS: Record<MunicipalStatus, string> = {
  presented: "Presentado",
  requirement: "Requerimiento abierto",
  corrected: "Subsanado",
  granted: "Licencia concedida",
};
export const REQUIREMENT_STATUS_LABELS: Record<RequirementStatus, string> = { open: "Abierto", corrected: "Subsanado" };

export const EDIT_REASON = "Solo el equipo que edita el proyecto puede registrar el trámite municipal.";
export const PRESENT_UNAVAILABLE =
  "Solo el equipo que edita el proyecto puede presentar el trámite, y solo en la fase 4 · Proyecto básico.";

/** The requirement waiting for its correction, if any. */
export function openRequirement(procedure: MunicipalProcedure): Requirement | null {
  return procedure.requirements.find((r) => r.status === "open") ?? null;
}

export const pendingTasks = (requirement: Requirement): number => requirement.tasks.filter((t) => !t.done).length;

/** Why the correction cannot be presented yet; `null` when it can. */
export function correctReason(procedure: MunicipalProcedure, requirement: Requirement): string | null {
  if (!procedure.permissions.actions.includes("correct")) return EDIT_REASON;
  const pending = pendingTasks(requirement);
  if (pending === 0) return null;
  return `Marca todas las tareas como hechas antes de subsanar (${pending === 1 ? "falta 1" : `faltan ${pending}`}).`;
}

const DAY_MS = 86_400_000;
const utcDay = (iso: string) => {
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year, month - 1, day);
};

/** How long is left until the deadline, counted in calendar days from `today`. */
export function deadlineLabel(due: string, today: string): string {
  const days = Math.round((utcDay(due) - utcDay(today)) / DAY_MS);
  if (days === 0) return "Vence hoy";
  if (days > 0) return days === 1 ? "Queda 1 día" : `Quedan ${days} días`;
  return days === -1 ? "Venció hace 1 día" : `Venció hace ${-days} días`;
}

/** The non-blank lines of a textarea, trimmed. */
export const splitLines = (text: string): string[] =>
  text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");

/** AAAA-MM-DD plus `days` calendar days. */
export function addDays(iso: string, days: number): string {
  return new Date(utcDay(iso) + days * DAY_MS).toISOString().slice(0, 10);
}

/** dd/mm/aaaa from AAAA-MM-DD. */
export const formatDate = (iso: string): string => iso.split("-").reverse().join("/");

// --- Shape of the answers ---

const INVALID = "La respuesta del trámite municipal no es válida. Inténtalo de nuevo.";
const invalid = () => new ApiError(200, "invalid_municipal_response", INVALID);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isNullableString = (value: unknown) => value === null || typeof value === "string";
const isOneOf = <T extends string>(options: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (options as readonly string[]).includes(value);

function isTask(value: unknown): value is RequirementTask {
  return isObject(value) && typeof value.id === "string" && typeof value.description === "string" && typeof value.done === "boolean";
}

function isRequirement(value: unknown): value is Requirement {
  if (!isObject(value)) return false;
  for (const key of ["id", "description", "received_on", "due_on", "issued_deliverable_id", "correction_deliverable_id"]) {
    if (typeof value[key] !== "string") return false;
  }
  if (typeof value.issued_version !== "number" || typeof value.correction_version !== "number") return false;
  if (!isOneOf(REQUIREMENT_STATUSES, value.status) || !isNullableString(value.completed_on)) return false;
  return Array.isArray(value.tasks) && value.tasks.every(isTask);
}

function isProcedure(value: unknown): value is MunicipalProcedure {
  if (!isObject(value) || typeof value.id !== "string" || typeof value.presented_on !== "string") return false;
  if (!isOneOf(MUNICIPAL_STATUSES, value.status) || !isNullableString(value.granted_on) || typeof value.version !== "number") return false;
  if (!Array.isArray(value.license_conditions) || !value.license_conditions.every((c) => typeof c === "string")) return false;
  if (!isNullableString(value.expected_answer)) return false;
  if (!Array.isArray(value.requirements) || !value.requirements.every(isRequirement)) return false;
  const { permissions } = value;
  return (
    isObject(permissions) &&
    typeof permissions.can_edit_project === "boolean" &&
    Array.isArray(permissions.actions) &&
    permissions.actions.every((a) => isOneOf(MUNICIPAL_ACTIONS, a))
  );
}

function checked(body: unknown): MunicipalProcedure {
  if (!isProcedure(body)) throw invalid();
  return body;
}

// --- HTTP ---

const municipalPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/municipal`;
const requirementPath = (code: string, requirementId: string) =>
  `${municipalPath(code)}/requirements/${encodeURIComponent(requirementId)}`;

export async function fetchMunicipalProcedure(code: string, request: ApiRequest = defaultRequest): Promise<MunicipalReading> {
  const body = await request<unknown>(municipalPath(code), { method: "GET" });
  if (!isObject(body) || typeof body.can_present !== "boolean") throw invalid();
  if (body.procedure !== null && !isProcedure(body.procedure)) throw invalid();
  return { procedure: body.procedure as MunicipalProcedure | null, can_present: body.can_present };
}

export async function presentProcedure(code: string, expectedResumption: string, request: ApiRequest = defaultRequest) {
  return checked(await request<unknown>(municipalPath(code), { method: "POST", body: { expected_resumption: expectedResumption } }));
}

export async function registerRequirement(code: string, input: RequirementInput, request: ApiRequest = defaultRequest) {
  return checked(await request<unknown>(`${municipalPath(code)}/requirements`, { method: "POST", body: input }));
}

export async function toggleRequirementTask(
  code: string,
  requirementId: string,
  taskId: string,
  done: boolean,
  request: ApiRequest = defaultRequest,
) {
  const path = `${requirementPath(code, requirementId)}/tasks/${encodeURIComponent(taskId)}`;
  return checked(await request<unknown>(path, { method: "PATCH", body: { done } }));
}

export async function correctRequirement(
  code: string,
  requirementId: string,
  expectedResumption: string,
  request: ApiRequest = defaultRequest,
) {
  const path = `${requirementPath(code, requirementId)}/correct`;
  return checked(await request<unknown>(path, { method: "POST", body: { expected_resumption: expectedResumption } }));
}

export async function grantLicense(code: string, conditions: string[], request: ApiRequest = defaultRequest) {
  return checked(await request<unknown>(`${municipalPath(code)}/license`, { method: "POST", body: { conditions } }));
}

// --- Client validation (mirrors the server; the server rules) ---

const TEXT_LIMIT = 2000;
const TASK_LIMIT = 500;
const CONDITION_LIMIT = 1000;
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
const length = (text: string) => Array.from(text).length;

function dateProblem(draft: string): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(draft.trim());
  if (!match) return "La fecha debe tener el formato AAAA-MM-DD.";
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  const exists = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return exists ? null : "La fecha no existe.";
}

function requiredDate(draft: string, missing: string): string | null {
  return draft.trim() === "" ? missing : dateProblem(draft);
}

function linesProblem(text: string, limit: number, missing: string, tooLong: string): string | null {
  const lines = splitLines(text);
  if (lines.length === 0) return missing;
  if (lines.some((line) => UNSTORABLE.test(line))) return "El texto contiene caracteres no válidos.";
  return lines.some((line) => length(line) > limit) ? tooLong : null;
}

/** The authority's expected answer: required, real and not before `today` (it closes the authority wait pause). */
export function validateExpectedResumption(draft: string, today: string): string | null {
  const problem = requiredDate(draft, "Indica la fecha prevista de respuesta.");
  if (problem) return problem;
  return draft.trim() < today ? "La fecha prevista no puede ser anterior a hoy." : null;
}

export function validateRequirementDescription(draft: string): string | null {
  const text = draft.trim();
  if (text === "") return "Describe lo que pide el ayuntamiento.";
  if (UNSTORABLE.test(text)) return "El texto contiene caracteres no válidos.";
  return length(text) > TEXT_LIMIT ? `Admite como máximo ${TEXT_LIMIT} caracteres.` : null;
}

export const validateReceivedOn = (draft: string) => requiredDate(draft, "Indica la fecha de recepción.");

export function validateDueOn(draft: string, receivedOn: string): string | null {
  const problem = requiredDate(draft, "Indica el plazo de subsanación.");
  if (problem) return problem;
  if (dateProblem(receivedOn) === null && draft.trim() < receivedOn.trim()) {
    return "El plazo no puede ser anterior a la fecha de recepción.";
  }
  return null;
}

export const validateTaskLines = (text: string) =>
  linesProblem(text, TASK_LIMIT, "Añade al menos una tarea (una por línea).", `Cada tarea admite como máximo ${TASK_LIMIT} caracteres.`);

export const validateConditionLines = (text: string) =>
  linesProblem(
    text,
    CONDITION_LIMIT,
    "Añade al menos una condición (una por línea).",
    `Cada condición admite como máximo ${CONDITION_LIMIT} caracteres.`,
  );

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface MunicipalApi {
  get(code: string): Promise<MunicipalReading>;
  present(code: string, expectedResumption: string): Promise<MunicipalProcedure>;
  require(code: string, input: RequirementInput): Promise<MunicipalProcedure>;
  toggleTask(code: string, requirementId: string, taskId: string, done: boolean): Promise<MunicipalProcedure>;
  correct(code: string, requirementId: string, expectedResumption: string): Promise<MunicipalProcedure>;
  grant(code: string, conditions: string[]): Promise<MunicipalProcedure>;
}

export function createMunicipalApi(request: ApiRequest = defaultRequest): MunicipalApi {
  return {
    get: (code) => fetchMunicipalProcedure(code, request),
    present: (code, expected) => presentProcedure(code, expected, request),
    require: (code, input) => registerRequirement(code, input, request),
    toggleTask: (code, requirementId, taskId, done) => toggleRequirementTask(code, requirementId, taskId, done, request),
    correct: (code, requirementId, expected) => correctRequirement(code, requirementId, expected, request),
    grant: (code, conditions) => grantLicense(code, conditions, request),
  };
}

// --- Simulated API ---

/** The only sample in phase 4 · Proyecto básico: the sample person edits it. */
const EDITABLE_SAMPLE = "PRY-EJ-006";

interface SampleDocument {
  id: string;
  version: number;
  issued_at: string;
  status: "issued" | "corrected";
}

/** Issued deliverables of the samples (same ids, names and versions as in `lib/deliverables`). */
const SAMPLE_DOCUMENTS: Record<string, SampleDocument[]> = {
  [EDITABLE_SAMPLE]: [
    { id: "DLV-EJ-006-1", version: 1, issued_at: "2026-11-25T10:00:00+00:00", status: "issued" },
    { id: "DLV-EJ-006-2", version: 2, issued_at: "2026-11-10T10:00:00+00:00", status: "issued" },
  ],
};

type StoredProcedure = Omit<MunicipalProcedure, "permissions">;

const SAMPLE_PROCEDURES: Record<string, StoredProcedure> = {
  "PRY-EJ-005": {
    id: "MUN-EJ-005",
    status: "granted",
    presented_on: "2026-06-02",
    granted_on: "2026-09-14",
    license_conditions: [
      "Inicio de las obras en un plazo de seis meses (ejemplo).",
      "Depósito de la fianza de gestión de residuos (ejemplo).",
      "Comunicar el nombramiento de la dirección facultativa (ejemplo).",
    ],
    version: 6,
    expected_answer: null,
    requirements: [
      {
        id: "REQ-EJ-005-1",
        description: "Justificar el cumplimiento de la normativa de accesibilidad en el acceso principal (ejemplo).",
        received_on: "2026-07-01",
        due_on: "2026-07-31",
        status: "corrected",
        completed_on: "2026-07-24",
        issued_deliverable_id: "DLV-EJ-005-0",
        issued_version: 1,
        correction_deliverable_id: "DLV-EJ-005-0",
        correction_version: 2,
        tasks: [
          { id: "TSK-EJ-005-1", description: "Completar la memoria de accesibilidad (ejemplo)", done: true },
          { id: "TSK-EJ-005-2", description: "Acotar la rampa en el plano de planta baja (ejemplo)", done: true },
        ],
      },
    ],
  },
};

const FIELD_LABELS: Record<string, string> = {
  fields: "Datos",
  expected_resumption: "Fecha prevista de respuesta",
  description: "Descripción",
  received_on: "Fecha de recepción",
  due_on: "Plazo de subsanación",
  tasks: "Tareas",
  deliverable_id: "Entregable emitido",
  conditions: "Condiciones",
  done: "Hecha",
};

const ACTION_VERBS: Record<MunicipalAction, string> = {
  require: "registrar un requerimiento",
  grant: "conceder la licencia",
  correct: "subsanar",
  toggle_task: "cambiar las tareas",
};

const fieldError = (field: string, reason: string) =>
  new ApiError(422, "invalid_field", `El campo «${FIELD_LABELS[field] ?? field}» no es válido: ${reason}.`, field);

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

/** The server's `allowed_actions`. */
function actionsOf(status: MunicipalStatus): MunicipalAction[] {
  if (status === "presented" || status === "corrected") return ["require", "grant"];
  if (status === "requirement") return ["correct", "toggle_task"];
  return [];
}

function requiredText(field: string, value: unknown, limit: number): string {
  if (typeof value !== "string" || value.trim() === "") throw fieldError(field, "es obligatorio");
  const text = value.trim();
  if (UNSTORABLE.test(text)) throw fieldError(field, "contiene caracteres no permitidos");
  if (length(text) > limit) throw fieldError(field, `admite como máximo ${limit} caracteres`);
  return text;
}

function isoDate(field: string, value: unknown): string {
  if (typeof value !== "string" || value.trim() === "") throw fieldError(field, "es obligatorio");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value.trim())) throw fieldError(field, "debe ser una fecha con formato aaaa-mm-dd");
  if (dateProblem(value) !== null) throw fieldError(field, "no es una fecha existente");
  return value.trim();
}

function textList(field: string, value: unknown, limit: number): string[] {
  if (!Array.isArray(value)) throw fieldError(field, "debe ser una lista de textos");
  if (value.length === 0) throw fieldError(field, "debe incluir al menos un elemento");
  return value.map((item) => requiredText(field, item, limit));
}

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server, never the network. Each
 * call gives a fresh state. PRY-EJ-006 (phase 4) starts without procedure; PRY-EJ-005 has a granted license.
 */
export function createSampleMunicipalApi({ today = todayIsoDate() }: { today?: string } = {}): MunicipalApi {
  const procedures = new Map<string, StoredProcedure | null>();
  const documents = new Map<string, SampleDocument[]>();
  let sequence = 0;
  const nextId = (prefix: string) => `${prefix}-EJ-9${String(++sequence).padStart(2, "0")}`;

  const known = (code: string) => {
    if (!isSampleProject(code)) throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    if (!procedures.has(code)) {
      procedures.set(code, SAMPLE_PROCEDURES[code] ? copy(SAMPLE_PROCEDURES[code]) : null);
      documents.set(code, copy(SAMPLE_DOCUMENTS[code] ?? []));
    }
    return procedures.get(code) ?? null;
  };
  const canEdit = (code: string) => code === EDITABLE_SAMPLE;
  const view = (code: string, stored: StoredProcedure): MunicipalProcedure => ({
    ...copy(stored),
    permissions: canEdit(code)
      ? { can_edit_project: true, actions: actionsOf(stored.status) }
      : { can_edit_project: false, actions: [] },
  });
  const checkPhase = (code: string) => {
    if (!canEdit(code)) {
      throw new ApiError(409, "not_in_phase_four", "El trámite municipal solo se registra con el proyecto en la fase 4 · Proyecto básico.");
    }
  };
  const existing = (code: string) => {
    const stored = known(code);
    if (!stored) throw new ApiError(404, "procedure_not_found", "Este proyecto aún no tiene trámite municipal presentado.");
    checkPhase(code);
    return stored;
  };
  const checkAction = (stored: StoredProcedure, action: MunicipalAction) => {
    if (!actionsOf(stored.status).includes(action)) {
      throw new ApiError(
        409,
        "invalid_transition",
        `No se puede ${ACTION_VERBS[action]} con el trámite en estado «${STATUS_LABELS[stored.status]}».`,
      );
    }
  };
  const findRequirement = (stored: StoredProcedure, requirementId: string) => {
    const found = stored.requirements.find((r) => r.id === requirementId);
    if (!found) throw new ApiError(404, "requirement_not_found", "No existe el requerimiento indicado en este trámite.");
    return found;
  };
  const expected = (value: unknown) => {
    const date = isoDate("expected_resumption", value);
    if (date < today) throw fieldError("expected_resumption", "no puede ser anterior a hoy");
    return date;
  };

  return {
    get: async (code) => {
      const stored = known(code);
      return { procedure: stored ? view(code, stored) : null, can_present: stored === null && canEdit(code) };
    },

    present: async (code, expectedResumption) => {
      const stored = known(code);
      checkPhase(code);
      if (stored) throw new ApiError(409, "already_presented", "El trámite municipal de este proyecto ya está presentado.");
      const created: StoredProcedure = {
        id: nextId("MUN"),
        status: "presented",
        presented_on: today,
        granted_on: null,
        license_conditions: [],
        version: 1,
        requirements: [],
        expected_answer: expected(expectedResumption),
      };
      procedures.set(code, created);
      return view(code, created);
    },

    require: async (code, input) => {
      const stored = existing(code);
      checkAction(stored, "require");
      const description = requiredText("description", input.description, TEXT_LIMIT);
      const receivedOn = isoDate("received_on", input.received_on);
      const dueOn = isoDate("due_on", input.due_on);
      if (dueOn < receivedOn) throw fieldError("due_on", "no puede ser anterior a la fecha de recepción");
      const tasks = textList("tasks", input.tasks, TASK_LIMIT);
      const issued = documents.get(code)!.filter((d) => d.status === "issued");
      const target =
        input.deliverable_id === undefined
          ? [...issued].sort((a, b) => a.issued_at.localeCompare(b.issued_at)).at(-1)
          : issued.find((d) => d.id === input.deliverable_id);
      if (!target) {
        throw new ApiError(409, "issued_deliverable_missing", "No hay ningún entregable emitido al que enlazar la corrección.");
      }
      const issuedVersion = target.version;
      Object.assign(target, { status: "corrected", version: issuedVersion + 1 });
      stored.requirements.push({
        id: nextId("REQ"),
        description,
        received_on: receivedOn,
        due_on: dueOn,
        status: "open",
        completed_on: null,
        issued_deliverable_id: target.id,
        issued_version: issuedVersion,
        correction_deliverable_id: target.id,
        correction_version: issuedVersion + 1,
        tasks: tasks.map((text) => ({ id: nextId("TSK"), description: text, done: false })),
      });
      Object.assign(stored, { status: "requirement", version: stored.version + 1, expected_answer: null });
      return view(code, stored);
    },

    toggleTask: async (code, requirementId, taskId, done) => {
      const stored = existing(code);
      checkAction(stored, "toggle_task");
      if (typeof done !== "boolean") throw fieldError("done", "debe ser verdadero o falso");
      const requirement = findRequirement(stored, requirementId);
      const task = requirement.tasks.find((t) => t.id === taskId);
      if (!task) throw new ApiError(404, "task_not_found", "No existe la tarea indicada en este requerimiento.");
      task.done = done;
      stored.version += 1;
      return view(code, stored);
    },

    correct: async (code, requirementId, expectedResumption) => {
      const stored = existing(code);
      checkAction(stored, "correct");
      const requirement = findRequirement(stored, requirementId);
      const pending = pendingTasks(requirement);
      if (pending > 0) {
        throw new ApiError(409, "pending_tasks", "Faltan tareas por hacer: márcalas todas antes de presentar la subsanación.");
      }
      const answer = expected(expectedResumption);
      Object.assign(requirement, { status: "corrected", completed_on: today });
      Object.assign(stored, { status: "corrected", version: stored.version + 1, expected_answer: answer });
      return view(code, stored);
    },

    grant: async (code, conditions) => {
      const stored = existing(code);
      checkAction(stored, "grant");
      const texts = textList("conditions", conditions, CONDITION_LIMIT);
      Object.assign(stored, { status: "granted", granted_on: today, license_conditions: texts, version: stored.version + 1, expected_answer: null });
      return view(code, stored);
    },
  };
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function municipalApiFor(code: string): MunicipalApi {
  return isSampleProject(code) ? createSampleMunicipalApi() : createMunicipalApi();
}
