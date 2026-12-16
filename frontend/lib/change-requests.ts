/**
 * Change requests (RGB-38): client of `/api/projects/{code}/change-requests`, the change register of a project. The
 * server decides permissions, transitions and what is valid; this module types the contract, checks the shape of the
 * answers, names things in Spanish and mirrors the server validation so the person sees the mistake next to the field
 * before sending. It also holds a simulated API for the fictitious `PRY-EJ-*` samples.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { isSampleProject } from "@/lib/projects";

// --- Contract ---

export const CHANGE_STATUSES = ["proposed", "analyzed", "approved", "rejected", "implemented"] as const;
export type ChangeStatus = (typeof CHANGE_STATUSES)[number];

export const CHANGE_ACTIONS = ["analyze", "approve", "reject", "implement"] as const;
export type ChangeAction = (typeof CHANGE_ACTIONS)[number];

export const DECISION_MEDIUMS = ["email", "meeting", "signature", "other"] as const;
export type DecisionMedium = (typeof DECISION_MEDIUMS)[number];

export const IMPACT_AREAS = ["scope", "design", "regulation", "schedule", "documentation"] as const;
export type ImpactAreaName = (typeof IMPACT_AREAS)[number];

export interface ImpactArea {
  applies: boolean;
  description: string;
}

export type Impact = Record<ImpactAreaName, ImpactArea>;

/** Computed by the server for the person asking; the front does not know roles. */
export interface ChangeRequestPermissions {
  can_edit: boolean;
  actions: ChangeAction[];
}

/** The eight fields of the one-page form. */
export interface ChangeRequestForm {
  origin: string;
  cause: string;
  description: string;
  impact: Impact;
  options: string[];
  recommendation: string;
  /** Free text, optional. */
  decision: string;
  /** Deliverable ids of the project (canonical UUIDs) or http(s) links. */
  affected_documents: string[];
}

/** Body of `PATCH .../change-requests/{id}`: only the changed fields. */
export type ChangeRequestEdit = Partial<ChangeRequestForm>;

export interface ChangeRequest extends ChangeRequestForm {
  id: string;
  status: ChangeStatus;
  /** Counts state changes (1 on creation). */
  version: number;
  /** AAAA-MM-DD, when the promoter decided; `null` until approved or rejected. */
  decision_date: string | null;
  decision_medium: DecisionMedium | null;
  decided_by: string | null;
  permissions: ChangeRequestPermissions;
}

/** The promoter's decision that goes with approve and reject. */
export interface Decision {
  decision_date: string;
  decision_medium: DecisionMedium;
}

export interface DeliverableOption {
  id: string;
  name: string;
}

// --- Spanish labels and rules ---

export const STATUS_LABELS: Record<ChangeStatus, string> = {
  proposed: "Propuesto",
  analyzed: "Analizado",
  approved: "Aprobado",
  rejected: "Rechazado",
  implemented: "Implantado",
};

export const ACTION_LABELS: Record<ChangeAction, string> = {
  analyze: "Analizar",
  approve: "Aprobar",
  reject: "Rechazar",
  implement: "Implantar",
};

/** The server's transition table: what can be done from each state. */
export const TRANSITIONS_BY_STATUS: Record<ChangeStatus, ChangeAction[]> = {
  proposed: ["analyze"],
  analyzed: ["approve", "reject"],
  approved: ["implement"],
  rejected: [],
  implemented: [],
};

/** The actions that record the promoter's decision (they need a date and a medium). */
export const DECISION_ACTIONS: ChangeAction[] = ["approve", "reject"];

const DECISION_REASON = "Solo el director de proyecto puede registrar la decisión del promotor.";

/** Why an action is disabled when the server does not grant it. */
export const ACTION_REASONS: Record<ChangeAction, string> = {
  analyze: "Solo el equipo que edita el proyecto puede analizar el cambio.",
  approve: DECISION_REASON,
  reject: DECISION_REASON,
  implement: "Solo el equipo que edita el proyecto puede implantar el cambio.",
};

export const EDIT_REASON = "Solo el equipo que edita el proyecto puede modificar este cambio.";

const LOCKED_WORDS: Partial<Record<ChangeStatus, string>> = {
  approved: "aprobado",
  rejected: "rechazado",
  implemented: "implantado",
};

/** Why a decided change cannot be modified; `null` while it is open. */
export function lockReason(status: ChangeStatus): string | null {
  const word = LOCKED_WORDS[status];
  return word ? `El cambio está ${word}: ya no se puede modificar.` : null;
}

export const IMPACT_LABELS: Record<ImpactAreaName, string> = {
  scope: "Alcance",
  design: "Diseño",
  regulation: "Normativa",
  schedule: "Plazo",
  documentation: "Documentación",
};

/** The area with its article, as in «el impacto en el alcance». */
export const IMPACT_ARTICLES: Record<ImpactAreaName, string> = {
  scope: "el alcance",
  design: "el diseño",
  regulation: "la normativa",
  schedule: "el plazo",
  documentation: "la documentación",
};

export const MEDIUM_LABELS: Record<DecisionMedium, string> = {
  email: "Correo",
  meeting: "Reunión",
  signature: "Firma",
  other: "Otro",
};

// --- HTTP client ---

const INVALID_MESSAGE = "La respuesta de los cambios no es válida. Inténtalo de nuevo.";
const INVALID_DELIVERABLES_MESSAGE = "La respuesta de los entregables no es válida. Inténtalo de nuevo.";
const invalidResponse = () => new ApiError(200, "invalid_change_requests_response", INVALID_MESSAGE);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function isValidChange(body: unknown): body is ChangeRequest {
  if (!isObject(body) || typeof body.id !== "string" || typeof body.version !== "number") return false;
  if (!(CHANGE_STATUSES as readonly unknown[]).includes(body.status) || !isObject(body.impact)) return false;
  const { permissions } = body;
  return isObject(permissions) && typeof permissions.can_edit === "boolean" && Array.isArray(permissions.actions);
}

function checkedChange(body: unknown): ChangeRequest {
  if (!isValidChange(body)) throw invalidResponse();
  return body;
}

const listPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/change-requests`;
const itemPath = (code: string, id: string) => `${listPath(code)}/${encodeURIComponent(id)}`;

export async function fetchChangeRequests(code: string, request: ApiRequest = defaultRequest): Promise<ChangeRequest[]> {
  const body = await request<unknown>(listPath(code), { method: "GET" });
  if (!Array.isArray(body) || !body.every(isValidChange)) throw invalidResponse();
  return body;
}

export async function createChangeRequest(
  code: string,
  form: ChangeRequestForm,
  request: ApiRequest = defaultRequest,
): Promise<ChangeRequest> {
  return checkedChange(await request<unknown>(listPath(code), { method: "POST", body: form }));
}

/** Saves only the given fields; a decided change answers 409 `change_request_locked`. */
export async function editChangeRequest(
  code: string,
  id: string,
  changes: ChangeRequestEdit,
  request: ApiRequest = defaultRequest,
): Promise<ChangeRequest> {
  return checkedChange(await request<unknown>(itemPath(code, id), { method: "PATCH", body: changes }));
}

/** Moves the change to its next state; approve and reject carry the promoter's decision. */
export async function transitionChangeRequest(
  code: string,
  id: string,
  action: ChangeAction,
  decision?: Decision,
  request: ApiRequest = defaultRequest,
): Promise<ChangeRequest> {
  const body = decision ? { action, ...decision } : { action };
  return checkedChange(await request<unknown>(`${itemPath(code, id)}/transitions`, { method: "POST", body }));
}

/** The project's deliverables, to pick the affected documents (only their id and name). */
export async function fetchDeliverableOptions(code: string, request: ApiRequest = defaultRequest): Promise<DeliverableOption[]> {
  const body = await request<unknown>(`/api/projects/${encodeURIComponent(code)}/deliverables`, { method: "GET" });
  if (!Array.isArray(body) || !body.every((d) => isObject(d) && typeof d.id === "string" && typeof d.name === "string")) {
    throw new ApiError(200, "invalid_deliverables_response", INVALID_DELIVERABLES_MESSAGE);
  }
  return body.map((d: Record<string, unknown>) => ({ id: d.id as string, name: d.name as string }));
}

// --- Forms and client validation (mirrors the server; the server rules) ---

const TEXT_LIMIT = 5000;
const LIST_LIMIT = 20;
const DECISION_YEARS = [2000, 2100] as const;
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
const DELIVERABLE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DOCUMENT_MESSAGE = "Cada documento debe ser un enlace http:// o https:// o un entregable del proyecto.";

/** Spanish names of the form fields, as the server names them in its messages. */
export const FIELD_LABELS: Record<string, string> = {
  origin: "Origen",
  cause: "Causa",
  description: "Descripción",
  impact: "Impacto",
  "impact.scope": "Impacto en el alcance",
  "impact.design": "Impacto en el diseño",
  "impact.regulation": "Impacto en la normativa",
  "impact.schedule": "Impacto en el plazo",
  "impact.documentation": "Impacto en la documentación",
  options: "Opciones estudiadas",
  recommendation: "Recomendación",
  decision: "Decisión",
  affected_documents: "Documentos afectados",
  decision_date: "Fecha de la decisión",
  decision_medium: "Medio de la decisión",
  fields: "Cambios",
};

const REQUIRED_MESSAGES = {
  origin: "El origen es obligatorio.",
  cause: "La causa es obligatoria.",
  description: "La descripción es obligatoria.",
  recommendation: "La recomendación es obligatoria.",
} as const;

const noImpact = (): Impact =>
  Object.fromEntries(IMPACT_AREAS.map((area) => [area, { applies: false, description: "" }])) as Impact;

export function emptyChangeRequestForm(): ChangeRequestForm {
  return {
    origin: "",
    cause: "",
    description: "",
    impact: noImpact(),
    options: [],
    recommendation: "",
    decision: "",
    affected_documents: [],
  };
}

/** The eight form fields of a change. */
export function formOf(change: ChangeRequest): ChangeRequestForm {
  return {
    origin: change.origin,
    cause: change.cause,
    description: change.description,
    impact: change.impact,
    options: change.options,
    recommendation: change.recommendation,
    decision: change.decision,
    affected_documents: change.affected_documents,
  };
}

/** An absolute http(s) link with a host and no whitespace: the same rule as the server. */
export function isWebLink(text: string): boolean {
  if (/\s/.test(text) || !/^https?:\/\/[^/?#\s]/i.test(text)) return false;
  try {
    const url = new URL(text);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "";
  } catch {
    return false;
  }
}

/** A deliverable id is a canonical (lowercase) UUID, as the server prints it. */
export const isDeliverableId = (text: string): boolean => DELIVERABLE_ID.test(text);

const nonBlank = (items: string[]) => items.map((item) => item.trim()).filter((item) => item !== "");

function textProblem(field: string, text: string): string | null {
  if (UNSTORABLE.test(text)) return `«${FIELD_LABELS[field]}» contiene caracteres no válidos.`;
  if (Array.from(text).length > TEXT_LIMIT) return `«${FIELD_LABELS[field]}» admite como máximo ${TEXT_LIMIT} caracteres.`;
  return null;
}

/** Problems of the form by the server's field name (e.g. `impact.scope`); empty when valid. */
export function validateChangeRequestForm(form: ChangeRequestForm): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const field of ["origin", "cause", "description", "recommendation"] as const) {
    const text = form[field].trim();
    const problem = text === "" ? REQUIRED_MESSAGES[field] : textProblem(field, text);
    if (problem) errors[field] = problem;
  }
  const decision = textProblem("decision", form.decision.trim());
  if (decision) errors.decision = decision;
  for (const area of IMPACT_AREAS) {
    const { applies, description } = form.impact[area];
    if (!applies) continue;
    const field = `impact.${area}`;
    const problem = description.trim() === "" ? `Describe el impacto en ${IMPACT_ARTICLES[area]}.` : textProblem(field, description.trim());
    if (problem) errors[field] = problem;
  }
  const options = nonBlank(form.options);
  if (options.length > LIST_LIMIT) errors.options = `Puedes añadir como máximo ${LIST_LIMIT} opciones.`;
  else {
    const problem = options.map((option) => textProblem("options", option)).find(Boolean);
    if (problem) errors.options = problem;
  }
  const documents = nonBlank(form.affected_documents);
  if (documents.length > LIST_LIMIT) errors.affected_documents = `Puedes indicar como máximo ${LIST_LIMIT} documentos.`;
  else if (documents.some((document) => !isWebLink(document) && !isDeliverableId(document))) {
    errors.affected_documents = DOCUMENT_MESSAGE;
  } else {
    const problem = documents.map((document) => textProblem("affected_documents", document)).find(Boolean);
    if (problem) errors.affected_documents = problem;
  }
  return errors;
}

/** The decision date as a real AAAA-MM-DD date; `null` otherwise. */
function parseDate(text: string): { year: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (!match) return null;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  date.setUTCFullYear(year);
  const real = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return real ? { year } : null;
}

/** Problems of the promoter's decision (both fields required); empty when valid. */
export function validateDecision(decision: { decision_date: string; decision_medium: string }): Record<string, string> {
  const errors: Record<string, string> = {};
  const date = decision.decision_date.trim();
  if (date === "") errors.decision_date = "La fecha de la decisión es obligatoria.";
  else {
    const parsed = parseDate(date);
    if (!parsed) errors.decision_date = "La fecha de la decisión debe ser una fecha real con el formato AAAA-MM-DD.";
    else if (parsed.year < DECISION_YEARS[0] || parsed.year > DECISION_YEARS[1]) {
      errors.decision_date = `La fecha de la decisión debe estar entre ${DECISION_YEARS[0]} y ${DECISION_YEARS[1]}.`;
    }
  }
  if (decision.decision_medium === "") errors.decision_medium = "El medio de la decisión es obligatorio.";
  else if (!(DECISION_MEDIUMS as readonly string[]).includes(decision.decision_medium)) {
    errors.decision_medium = "El medio de la decisión debe ser correo, reunión, firma u otro.";
  }
  return errors;
}

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface ChangeRequestsApi {
  list(code: string): Promise<ChangeRequest[]>;
  create(code: string, form: ChangeRequestForm): Promise<ChangeRequest>;
  edit(code: string, id: string, changes: ChangeRequestEdit): Promise<ChangeRequest>;
  transition(code: string, id: string, action: ChangeAction, decision?: Decision): Promise<ChangeRequest>;
  deliverables(code: string): Promise<DeliverableOption[]>;
}

export function createChangeRequestsApi(request: ApiRequest = defaultRequest): ChangeRequestsApi {
  return {
    list: (code) => fetchChangeRequests(code, request),
    create: (code, form) => createChangeRequest(code, form, request),
    edit: (code, id, changes) => editChangeRequest(code, id, changes, request),
    transition: (code, id, action, decision) => transitionChangeRequest(code, id, action, decision, request),
    deliverables: (code) => fetchDeliverableOptions(code, request),
  };
}

// Fictitious samples: invented texts, ejemplo.example links and made-up UUIDs, never real clients.

const SAMPLE_DIRECTOR = "director-ejemplo";

/** Deliverables of every sample project, with UUIDs like the server's. */
const SAMPLE_DELIVERABLES: DeliverableOption[] = [
  { id: "d0000000-0000-4000-8000-0000000000e1", name: "Planos de planta (ejemplo)" },
  { id: "d0000000-0000-4000-8000-0000000000e2", name: "Memoria descriptiva (ejemplo)" },
  { id: "d0000000-0000-4000-8000-0000000000e3", name: "Presupuesto (ejemplo)" },
];

/** Who the sample person is in each sample: the project director of PRY-EJ-003; the editing team elsewhere. */
const SAMPLE_DIRECTED = new Set(["PRY-EJ-003"]);

type StoredChange = Omit<ChangeRequest, "permissions">;

function sampleImpact(areas: Partial<Record<ImpactAreaName, string>>): Impact {
  const impact = noImpact();
  for (const [area, description] of Object.entries(areas)) impact[area as ImpactAreaName] = { applies: true, description };
  return impact;
}

function sampleChange(id: string, status: ChangeStatus, version: number, fields: Partial<StoredChange>): StoredChange {
  const decided = status !== "proposed" && status !== "analyzed";
  return {
    id,
    origin: "Petición del promotor (ejemplo)",
    cause: "El promotor quiere más luz natural (ejemplo).",
    description: "Cambio de ejemplo",
    impact: sampleImpact({ design: "Huecos de fachada mayores (ejemplo)." }),
    options: ["Ventanas más altas (ejemplo)", "Lucernario (ejemplo)"],
    recommendation: "Ventanas más altas (ejemplo).",
    decision: "",
    affected_documents: [SAMPLE_DELIVERABLES[0].id, "https://ejemplo.example/cambios/carpeta"],
    status,
    version,
    decision_date: decided ? "2026-11-20" : null,
    decision_medium: decided ? "meeting" : null,
    decided_by: decided ? SAMPLE_DIRECTOR : null,
    ...fields,
  };
}

function sampleChanges(): Record<string, StoredChange[]> {
  return {
    "PRY-EJ-001": [
      sampleChange("c0000000-0000-4000-8000-000000000101", "proposed", 1, {
        description: "Ampliar la cocina hacia el patio (ejemplo)",
        impact: sampleImpact({ scope: "Seis metros cuadrados más (ejemplo).", schedule: "Una semana más (ejemplo)." }),
      }),
      sampleChange("c0000000-0000-4000-8000-000000000102", "analyzed", 2, {
        origin: "Revisión técnica (ejemplo)",
        description: "Cambiar la carpintería exterior (ejemplo)",
      }),
      sampleChange("c0000000-0000-4000-8000-000000000103", "approved", 3, {
        description: "Sustituir la cubierta plana por inclinada (ejemplo)",
        decision: "Se aprueba la cubierta inclinada (ejemplo).",
        decision_medium: "signature",
      }),
      sampleChange("c0000000-0000-4000-8000-000000000104", "rejected", 3, {
        description: "Añadir un sótano (ejemplo)",
        decision: "El promotor no asume el sobrecoste (ejemplo).",
        decision_medium: "email",
        affected_documents: ["https://ejemplo.example/cambios/sotano"],
      }),
    ],
    "PRY-EJ-003": [
      sampleChange("c0000000-0000-4000-8000-000000000301", "proposed", 1, {
        description: "Mover el acceso al garaje (ejemplo)",
        impact: sampleImpact({ regulation: "Revisar el vado con el ayuntamiento (ejemplo)." }),
      }),
      sampleChange("c0000000-0000-4000-8000-000000000302", "analyzed", 2, {
        origin: "Revisión de obra (ejemplo)",
        description: "Cambiar el pavimento de planta baja (ejemplo)",
        impact: sampleImpact({ documentation: "Actualizar la memoria de calidades (ejemplo)." }),
        affected_documents: [SAMPLE_DELIVERABLES[1].id],
      }),
      sampleChange("c0000000-0000-4000-8000-000000000303", "approved", 3, {
        description: "Añadir placas solares (ejemplo)",
        decision: "Se aprueban las placas (ejemplo).",
      }),
      sampleChange("c0000000-0000-4000-8000-000000000304", "rejected", 3, {
        description: "Piscina en la parcela (ejemplo)",
        decision_medium: "email",
      }),
      sampleChange("c0000000-0000-4000-8000-000000000305", "implemented", 4, {
        description: "Mover la escalera (ejemplo)",
        decision_medium: "other",
      }),
    ],
  };
}

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

const invalidField = (field: string, reason: string) =>
  new ApiError(422, "invalid_field", `El campo «${FIELD_LABELS[field] ?? field}» no es válido: ${reason}.`, field);

function requiredText(field: string, value: unknown): string {
  if (typeof value !== "string" || value.trim() === "") throw invalidField(field, "es obligatorio");
  return checkedText(field, value.trim());
}

function checkedText(field: string, text: string): string {
  if (UNSTORABLE.test(text)) throw invalidField(field, "contiene caracteres no permitidos");
  if (Array.from(text).length > TEXT_LIMIT) throw invalidField(field, `admite como máximo ${TEXT_LIMIT} caracteres`);
  return text;
}

function textList(field: string, value: unknown): string[] {
  if (!Array.isArray(value) || !value.every((item) => typeof item === "string")) throw invalidField(field, "debe ser una lista de textos");
  return nonBlank(value).map((item) => checkedText(field, item));
}

function parsedImpact(value: unknown): Impact {
  const keys = isObject(value) ? Object.keys(value).sort() : [];
  if (!isObject(value) || keys.join() !== [...IMPACT_AREAS].sort().join()) {
    throw invalidField("impact", "debe incluir alcance, diseño, normativa, plazo y documentación");
  }
  const impact = noImpact();
  for (const area of IMPACT_AREAS) {
    const field = `impact.${area}`;
    const entry = value[area];
    if (!isObject(entry) || typeof entry.applies !== "boolean" || typeof entry.description !== "string") {
      throw invalidField(field, "debe indicar si aplica y su descripción");
    }
    if (!entry.applies) continue;
    const description = entry.description.trim();
    if (description === "") throw invalidField(field, "la descripción es obligatoria si el área está marcada");
    impact[area] = { applies: true, description: checkedText(field, description) };
  }
  return impact;
}

/** The server's validation of each form field, for the simulated API. */
function parseField(field: keyof ChangeRequestForm, value: unknown, deliverables: Set<string>): unknown {
  switch (field) {
    case "origin":
    case "cause":
    case "description":
    case "recommendation":
      return requiredText(field, value);
    case "decision":
      if (value === null || value === undefined) return "";
      if (typeof value !== "string") throw invalidField(field, "debe ser un texto");
      return checkedText(field, value.trim());
    case "impact":
      return parsedImpact(value);
    case "options": {
      const options = textList(field, value ?? []);
      if (options.length > LIST_LIMIT) throw invalidField(field, `admite como máximo ${LIST_LIMIT} opciones`);
      return options;
    }
    case "affected_documents": {
      const documents = textList(field, value ?? []);
      if (documents.length > LIST_LIMIT) throw invalidField(field, `admite como máximo ${LIST_LIMIT} documentos`);
      if (documents.some((document) => !isWebLink(document) && !isDeliverableId(document))) {
        throw invalidField(field, "cada documento debe ser un enlace http:// o https:// o un entregable del proyecto");
      }
      if (documents.some((document) => isDeliverableId(document) && !deliverables.has(document))) {
        throw invalidField(field, "hay un entregable que no pertenece a este proyecto");
      }
      return documents;
    }
  }
}

const FORM_FIELDS: (keyof ChangeRequestForm)[] = [
  "origin",
  "cause",
  "description",
  "impact",
  "options",
  "recommendation",
  "decision",
  "affected_documents",
];

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server, never the network. Each
 * call gives a fresh state. The sample person edits every sample and is the project director only of PRY-EJ-003.
 */
export function createSampleChangeRequestsApi(): ChangeRequestsApi {
  const store = new Map<string, StoredChange[]>(Object.entries(sampleChanges()));
  const deliverableIds = new Set(SAMPLE_DELIVERABLES.map((d) => d.id));
  let created = 0;

  const changesOf = (code: string): StoredChange[] => {
    if (!isSampleProject(code)) throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    if (!store.has(code)) store.set(code, []);
    return store.get(code)!;
  };

  const find = (code: string, id: string): StoredChange => {
    const change = changesOf(code).find((c) => c.id === id);
    if (!change) throw new ApiError(404, "change_request_not_found", "No existe el cambio indicado en este proyecto.");
    return change;
  };

  const view = (code: string, change: StoredChange): ChangeRequest => {
    const director = SAMPLE_DIRECTED.has(code);
    const actions = TRANSITIONS_BY_STATUS[change.status].filter((action) => director || !DECISION_ACTIONS.includes(action));
    return copy({ ...change, permissions: { can_edit: lockReason(change.status) === null, actions } });
  };

  const save = (code: string, change: StoredChange): ChangeRequest => {
    const changes = changesOf(code);
    changes[changes.findIndex((c) => c.id === change.id)] = change;
    return view(code, change);
  };

  return {
    list: async (code) => changesOf(code).map((change) => view(code, change)),
    create: async (code, form) => {
      const changes = changesOf(code);
      const data = isObject(form) ? (form as unknown as Record<string, unknown>) : {};
      const fields = Object.fromEntries(FORM_FIELDS.map((field) => [field, parseField(field, data[field], deliverableIds)]));
      created += 1;
      const change: StoredChange = {
        ...(fields as unknown as ChangeRequestForm),
        id: `c0000000-0000-4000-8000-${String(900000000000 + created)}`,
        status: "proposed",
        version: 1,
        decision_date: null,
        decision_medium: null,
        decided_by: null,
      };
      changes.push(change);
      return view(code, change);
    },
    edit: async (code, id, edit) => {
      const change = find(code, id);
      if (lockReason(change.status) !== null) {
        throw new ApiError(409, "change_request_locked", `El cambio está «${STATUS_LABELS[change.status]}»: ya no se puede modificar.`);
      }
      const entries = Object.entries(edit ?? {});
      if (entries.length === 0) throw invalidField("fields", "no hay cambios que guardar");
      const updated: Record<string, unknown> = { ...change };
      for (const [field, value] of entries) {
        if (!(FORM_FIELDS as string[]).includes(field)) throw invalidField(field, "no existe o no se puede editar aquí");
        updated[field] = parseField(field as keyof ChangeRequestForm, value, deliverableIds);
      }
      return save(code, updated as unknown as StoredChange);
    },
    transition: async (code, id, action, decision) => {
      const change = find(code, id);
      if (!TRANSITIONS_BY_STATUS[change.status].includes(action)) {
        const verb = (ACTION_LABELS[action] ?? String(action)).toLowerCase();
        throw new ApiError(
          409,
          "invalid_transition",
          `No se puede ${verb} un cambio en estado «${STATUS_LABELS[change.status]}»: esa transición no está permitida.`,
        );
      }
      const deciding = DECISION_ACTIONS.includes(action);
      if (deciding && !SAMPLE_DIRECTED.has(code)) {
        throw new ApiError(403, "forbidden", "No tienes permiso para esta acción sobre el cambio. Pueden hacerlo: Director de proyecto.");
      }
      const next: StoredChange = { ...change, status: nextStatus(action), version: change.version + 1 };
      if (deciding) {
        const problems = validateDecision({
          decision_date: decision?.decision_date ?? "",
          decision_medium: decision?.decision_medium ?? "",
        });
        if (problems.decision_date) throw invalidField("decision_date", decisionReason("decision_date", decision?.decision_date));
        if (problems.decision_medium) throw invalidField("decision_medium", decisionReason("decision_medium", decision?.decision_medium));
        next.decision_date = decision!.decision_date;
        next.decision_medium = decision!.decision_medium;
        next.decided_by = SAMPLE_DIRECTOR;
      }
      return save(code, next);
    },
    deliverables: async (code) => {
      changesOf(code);
      return copy(SAMPLE_DELIVERABLES);
    },
  };
}

const NEXT_STATUS: Record<ChangeAction, ChangeStatus> = {
  analyze: "analyzed",
  approve: "approved",
  reject: "rejected",
  implement: "implemented",
};
const nextStatus = (action: ChangeAction): ChangeStatus => NEXT_STATUS[action];

/** The server's reason for a missing or invalid decision field. */
function decisionReason(field: "decision_date" | "decision_medium", value: string | undefined): string {
  if (field === "decision_medium") return value ? "debe ser correo, reunión, firma u otro" : "es obligatorio para aprobar o rechazar";
  if (!value) return "es obligatoria para aprobar o rechazar";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return "debe tener el formato AAAA-MM-DD";
  const parsed = parseDate(value);
  return parsed ? `debe estar entre ${DECISION_YEARS[0]} y ${DECISION_YEARS[1]}` : "no es una fecha real";
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function changeRequestsApiFor(code: string): ChangeRequestsApi {
  return isSampleProject(code) ? createSampleChangeRequestsApi() : createChangeRequestsApi();
}
