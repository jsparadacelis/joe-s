/**
 * Risks, issues and decisions (RGB-39): client of `/api/projects/{code}/risks` and `/decisions`. The server decides
 * permissions, transitions and what is valid; this module types the contract, checks the shape of the answers, names
 * things in Spanish and replicates the server validation so the person sees the mistake next to the field before
 * sending. It also holds a simulated API for the fictitious `PRY-EJ-*` samples. No AI path exists here: a proposal from
 * an alert waits for a person to accept or dismiss it.
 */
import { fetchAlerts, type Alert } from "@/lib/alerts-api";
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { fetchMembers, type Member } from "@/lib/members";
import { isSampleProject } from "@/lib/projects";

export type RiskKind = "risk" | "issue";
export type RiskStatus = "proposed" | "open" | "closed" | "dismissed";
export type Impact = "low" | "medium" | "high";
export type RiskAction = "accept" | "dismiss" | "close" | "occur";

export const RISK_KINDS: readonly RiskKind[] = ["risk", "issue"];
export const RISK_STATUSES: readonly RiskStatus[] = ["proposed", "open", "closed", "dismissed"];
export const IMPACTS: readonly Impact[] = ["low", "medium", "high"];
export const RISK_ACTIONS: readonly RiskAction[] = ["accept", "dismiss", "close", "occur"];

/** Computed by the server; the front does not know roles. */
export interface RiskPermissions {
  can_edit: boolean;
  actions: RiskAction[];
}

export interface Risk {
  id: string;
  kind: RiskKind;
  status: RiskStatus;
  description: string;
  impact: Impact;
  owner_id: string | null;
  response: string | null;
  /** AAAA-MM-DD or null. */
  review_on: string | null;
  /** Code of the cross-data alert the proposal came from. */
  origin_alert: string | null;
  dismissal_reason: string | null;
  /** On an issue: the risk that occurred. */
  from_risk_id: string | null;
  /** On a risk that occurred: the issue it became. */
  issue_id: string | null;
  version: number;
  permissions: RiskPermissions;
}

export interface RiskInput {
  kind: RiskKind;
  description: string;
  impact: Impact;
  owner_id: string;
  response: string | null;
  review_on: string | null;
}

/** Body of `PATCH .../risks/{id}`: only the fields that change; `null` clears the response or the review date. */
export type RiskChanges = Partial<{
  description: string;
  impact: Impact;
  owner_id: string | null;
  response: string | null;
  review_on: string | null;
}>;

export interface RiskTransitionInput {
  action: RiskAction;
  reason?: string;
}

export interface Decision {
  id: string;
  summary: string;
  decided_by: string;
  /** AAAA-MM-DD. */
  decided_on: string;
  recorded_by: string;
  supersedes: string | null;
  superseded_by: string | null;
  permissions: { can_supersede: boolean };
}

export interface DecisionInput {
  summary: string;
  decided_by: string;
  decided_on: string;
  supersedes?: string;
}

// --- Labels, actions and reasons ---

export const KIND_LABELS: Record<RiskKind, string> = { risk: "Riesgo", issue: "Incidencia" };
export const STATUS_LABELS: Record<RiskStatus, string> = {
  proposed: "Propuesto",
  open: "Abierto",
  closed: "Cerrado",
  dismissed: "Descartado",
};
export const IMPACT_LABELS: Record<Impact, string> = { low: "Bajo", medium: "Medio", high: "Alto" };
export const ACTION_LABELS: Record<RiskAction, string> = {
  accept: "Aceptar",
  dismiss: "Descartar",
  close: "Cerrar",
  occur: "Ha ocurrido",
};

/** Why a person cannot run an action the item would accept: only the editing team acts. */
export const ACTION_REASONS: Record<RiskAction, string> = {
  accept: "Solo el equipo que edita el proyecto puede aceptar un riesgo propuesto.",
  dismiss: "Solo el equipo que edita el proyecto puede descartar un riesgo propuesto.",
  close: "Solo el equipo que edita el proyecto puede cerrar riesgos e incidencias.",
  occur: "Solo el equipo que edita el proyecto puede marcar un riesgo como ocurrido.",
};
export const EDIT_REASON = "Solo el equipo que edita el proyecto puede modificar los riesgos y las incidencias.";
export const OWNER_REQUIRED_TO_ACCEPT = "Asigna un propietario antes de aceptarlo.";
const SUPERSEDED_REASON = "Ya fue sustituida: sustituye la más reciente de la cadena.";
const SUPERSEDE_FORBIDDEN_REASON = "Solo el equipo que edita el proyecto puede sustituir decisiones.";

/** The server's transitions by kind and status (`_TRANSITIONS` in `risks/domain/risk.py`), in its order. */
export function validActions(kind: RiskKind, status: RiskStatus): RiskAction[] {
  if (kind === "risk" && status === "proposed") return ["accept", "dismiss"];
  if (status === "open") return kind === "risk" ? ["close", "occur"] : ["close"];
  return [];
}

/** Why a closed or dismissed item cannot be edited; `null` while it is editable. */
export function lockReason(status: RiskStatus): string | null {
  if (status === "closed") return "Está cerrado: no se puede modificar ni reabrir. Si vuelve a hacer falta, registra uno nuevo.";
  if (status === "dismissed") return "Está descartado: no se puede modificar. Si vuelve a hacer falta, registra uno nuevo.";
  return null;
}

/** Why a decision cannot be superseded; `null` when it can. */
export function supersedeReason(decision: Decision): string | null {
  if (decision.superseded_by !== null) return SUPERSEDED_REASON;
  return decision.permissions.can_supersede ? null : SUPERSEDE_FORBIDDEN_REASON;
}

/** The owner as the member's email. */
export function ownerLabel(ownerId: string | null, members: readonly Member[]): string {
  if (ownerId === null) return "Sin propietario";
  return members.find((m) => m.id === ownerId)?.email ?? "Persona desconocida";
}

/** dd/mm/aaaa from AAAA-MM-DD. */
export const formatDate = (iso: string): string => iso.split("-").reverse().join("/");

// --- Shape of the answers ---

const INVALID_RISKS = "La respuesta de los riesgos no es válida. Inténtalo de nuevo.";
const INVALID_DECISIONS = "La respuesta de las decisiones no es válida. Inténtalo de nuevo.";
const invalidRisks = () => new ApiError(200, "invalid_risks_response", INVALID_RISKS);
const invalidDecisions = () => new ApiError(200, "invalid_decisions_response", INVALID_DECISIONS);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isNullableString = (value: unknown) => value === null || typeof value === "string";
const isOneOf = <T extends string>(options: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (options as readonly string[]).includes(value);

function isRisk(body: unknown): body is Risk {
  if (!isObject(body) || typeof body.id !== "string" || typeof body.description !== "string") return false;
  if (!isOneOf(RISK_KINDS, body.kind) || !isOneOf(RISK_STATUSES, body.status) || !isOneOf(IMPACTS, body.impact)) return false;
  if (typeof body.version !== "number") return false;
  for (const key of ["owner_id", "response", "review_on", "origin_alert", "dismissal_reason", "from_risk_id", "issue_id"]) {
    if (!isNullableString(body[key])) return false;
  }
  const { permissions } = body;
  return (
    isObject(permissions) &&
    typeof permissions.can_edit === "boolean" &&
    Array.isArray(permissions.actions) &&
    permissions.actions.every((a) => isOneOf(RISK_ACTIONS, a))
  );
}

function isDecision(body: unknown): body is Decision {
  if (!isObject(body)) return false;
  const { id, summary, decided_by, decided_on, recorded_by, supersedes, superseded_by, permissions } = body;
  if (typeof id !== "string" || typeof summary !== "string" || typeof decided_by !== "string") return false;
  if (typeof decided_on !== "string" || typeof recorded_by !== "string") return false;
  if (!isNullableString(supersedes) || !isNullableString(superseded_by)) return false;
  return isObject(permissions) && typeof permissions.can_supersede === "boolean";
}

function checkedRisk(body: unknown): Risk {
  if (!isRisk(body)) throw invalidRisks();
  return body;
}

function checkedDecision(body: unknown): Decision {
  if (!isDecision(body)) throw invalidDecisions();
  return body;
}

// --- HTTP ---

const risksPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/risks`;
const decisionsPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/decisions`;

export async function fetchRisks(code: string, request: ApiRequest = defaultRequest): Promise<Risk[]> {
  const body = await request<unknown>(risksPath(code), { method: "GET" });
  if (!Array.isArray(body)) throw invalidRisks();
  return body.map(checkedRisk);
}

export async function createRisk(code: string, input: RiskInput, request: ApiRequest = defaultRequest): Promise<Risk> {
  return checkedRisk(await request<unknown>(risksPath(code), { method: "POST", body: input }));
}

/** Proposes a risk from an active alert of the sheet; it is born «proposed» and waits for a person. */
export async function proposeRiskFromAlert(code: string, alertCode: string, request: ApiRequest = defaultRequest): Promise<Risk> {
  return checkedRisk(await request<unknown>(`${risksPath(code)}/from-alert`, { method: "POST", body: { alert_code: alertCode } }));
}

export async function editRisk(code: string, id: string, changes: RiskChanges, request: ApiRequest = defaultRequest): Promise<Risk> {
  return checkedRisk(await request<unknown>(`${risksPath(code)}/${encodeURIComponent(id)}`, { method: "PATCH", body: changes }));
}

export async function transitionRisk(
  code: string,
  id: string,
  transition: RiskTransitionInput,
  request: ApiRequest = defaultRequest,
): Promise<Risk> {
  const body = transition.reason === undefined ? { action: transition.action } : { action: transition.action, reason: transition.reason };
  return checkedRisk(await request<unknown>(`${risksPath(code)}/${encodeURIComponent(id)}/transitions`, { method: "POST", body }));
}

export async function fetchDecisions(code: string, request: ApiRequest = defaultRequest): Promise<Decision[]> {
  const body = await request<unknown>(decisionsPath(code), { method: "GET" });
  if (!Array.isArray(body)) throw invalidDecisions();
  return body.map(checkedDecision);
}

export async function recordDecision(code: string, input: DecisionInput, request: ApiRequest = defaultRequest): Promise<Decision> {
  return checkedDecision(await request<unknown>(decisionsPath(code), { method: "POST", body: input }));
}

// --- Client validation (mirrors the server; the server rules) ---

const TEXT_LIMIT = 2000;
const REASON_LIMIT = 1000;
const DECIDED_BY_LIMIT = 200;
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
const length = (text: string) => Array.from(text).length;

function textProblem(draft: string, limit: number, required: string | null): string | null {
  const text = draft.trim();
  if (text === "") return required;
  if (UNSTORABLE.test(text)) return "El texto contiene caracteres no válidos.";
  return length(text) > limit ? `Admite como máximo ${limit} caracteres.` : null;
}

function dateProblem(draft: string): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(draft.trim());
  if (!match) return "La fecha debe tener el formato AAAA-MM-DD.";
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  const exists = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return exists ? null : "La fecha no existe.";
}

export const validateRiskDescription = (draft: string) => textProblem(draft, TEXT_LIMIT, "La descripción es obligatoria.");
export const validateRiskResponse = (draft: string) => textProblem(draft, TEXT_LIMIT, null);
export const validateReviewOn = (draft: string) => (draft.trim() === "" ? null : dateProblem(draft));
export const validateOwner = (draft: string) => (draft.trim() === "" ? "El propietario es obligatorio." : null);
export const validateDismissalReason = (draft: string) => textProblem(draft, REASON_LIMIT, "El motivo es obligatorio.");
export const validateDecisionSummary = (draft: string) => textProblem(draft, TEXT_LIMIT, "Indica qué se decidió.");
export const validateDecidedBy = (draft: string) => textProblem(draft, DECIDED_BY_LIMIT, "Indica quién tomó la decisión.");

/** The decision date is required, real and not after `today` (AAAA-MM-DD). */
export function validateDecidedOn(draft: string, today: string): string | null {
  if (draft.trim() === "") return "Indica la fecha de la decisión.";
  const problem = dateProblem(draft);
  if (problem) return problem;
  return draft.trim() > today ? "La fecha de la decisión no puede ser futura." : null;
}

/** Today's local date as AAAA-MM-DD. */
export function localToday(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface RisksApi {
  list(code: string): Promise<Risk[]>;
  create(code: string, input: RiskInput): Promise<Risk>;
  proposeFromAlert(code: string, alertCode: string): Promise<Risk>;
  edit(code: string, id: string, changes: RiskChanges): Promise<Risk>;
  transition(code: string, id: string, transition: RiskTransitionInput): Promise<Risk>;
  listDecisions(code: string): Promise<Decision[]>;
  recordDecision(code: string, input: DecisionInput): Promise<Decision>;
  /** The study members, to choose and show owners. */
  members(): Promise<Member[]>;
  /** The active cross-data alerts of the project sheet. */
  alerts(code: string): Promise<Alert[]>;
}

export function createRisksApi(request: ApiRequest = defaultRequest): RisksApi {
  return {
    list: (code) => fetchRisks(code, request),
    create: (code, input) => createRisk(code, input, request),
    proposeFromAlert: (code, alertCode) => proposeRiskFromAlert(code, alertCode, request),
    edit: (code, id, changes) => editRisk(code, id, changes, request),
    transition: (code, id, transition) => transitionRisk(code, id, transition, request),
    listDecisions: (code) => fetchDecisions(code, request),
    recordDecision: (code, input) => recordDecision(code, input, request),
    members: () => fetchMembers(request),
    alerts: (code) => fetchAlerts(code, request),
  };
}

// --- Simulated API ---

const SAMPLE_USER = "usuario-ejemplo";
const READ_ONLY_SAMPLE = "PRY-EJ-002";

const SAMPLE_MEMBERS: Member[] = [
  { id: "MEM-EJ-001", email: "arquitecta@ejemplo.example", role: "architect", qualifications: [], status: "active" },
  { id: "MEM-EJ-002", email: "tecnico@ejemplo.example", role: "technical_lead", qualifications: [], status: "active" },
  { id: "MEM-EJ-003", email: "direccion@ejemplo.example", role: "project_director", qualifications: [], status: "active" },
];

const SAMPLE_ALERTS: Record<string, Alert[]> = {
  "PRY-EJ-001": [
    {
      code: "slope_vs_type",
      severity: "warning",
      message: "La pendiente de la parcela no encaja con el tipo de vivienda (ejemplo).",
      suggestion: "Revisar la topografía con el cliente (ejemplo).",
      fields: ["slope"],
    },
    {
      code: "flood_zone",
      severity: "info",
      message: "La parcela está cerca de una zona inundable (ejemplo).",
      suggestion: "Consultar el mapa de riesgos con el cliente (ejemplo).",
      fields: ["flood"],
    },
  ],
};

type StoredRisk = Omit<Risk, "permissions">;
type StoredDecision = Omit<Decision, "permissions">;

const blank = { origin_alert: null, dismissal_reason: null, from_risk_id: null, issue_id: null };

const SAMPLE_RISKS: Record<string, StoredRisk[]> = {
  "PRY-EJ-001": [
    {
      ...blank,
      id: "RSK-EJ-001",
      kind: "risk",
      status: "open",
      description: "Retraso en la licencia de obra (ejemplo)",
      impact: "high",
      owner_id: "MEM-EJ-001",
      response: "Adelantar la documentación al ayuntamiento (ejemplo).",
      review_on: "2027-01-15",
      version: 2,
    },
    {
      ...blank,
      id: "RSK-EJ-002",
      kind: "risk",
      status: "proposed",
      description: "La pendiente de la parcela no encaja con el tipo de vivienda (ejemplo).",
      impact: "medium",
      owner_id: null,
      response: "Revisar la topografía con el cliente (ejemplo).",
      review_on: null,
      origin_alert: "slope_vs_type",
      version: 1,
    },
    {
      ...blank,
      id: "RSK-EJ-003",
      kind: "issue",
      status: "open",
      description: "Filtración en el sótano de la vivienda colindante (ejemplo)",
      impact: "medium",
      owner_id: "MEM-EJ-002",
      response: "Inspección conjunta con la propiedad vecina (ejemplo).",
      review_on: "2026-12-20",
      version: 1,
    },
    {
      ...blank,
      id: "RSK-EJ-004",
      kind: "risk",
      status: "dismissed",
      description: "Subida del precio del acero (ejemplo)",
      impact: "low",
      owner_id: null,
      response: null,
      review_on: null,
      dismissal_reason: "Ya está cubierto por el contrato (ejemplo).",
      version: 2,
    },
    {
      ...blank,
      id: "RSK-EJ-005",
      kind: "risk",
      status: "closed",
      description: "Lluvias durante la excavación (ejemplo)",
      impact: "medium",
      owner_id: "MEM-EJ-003",
      response: "Prever bombeo y lonas (ejemplo).",
      review_on: "2026-11-30",
      issue_id: "RSK-EJ-006",
      version: 3,
    },
    {
      ...blank,
      id: "RSK-EJ-006",
      kind: "issue",
      status: "open",
      description: "Lluvias durante la excavación (ejemplo)",
      impact: "medium",
      owner_id: "MEM-EJ-003",
      response: "Prever bombeo y lonas (ejemplo).",
      review_on: "2026-11-30",
      from_risk_id: "RSK-EJ-005",
      version: 1,
    },
    {
      ...blank,
      id: "RSK-EJ-007",
      kind: "issue",
      status: "closed",
      description: "Retraso en la entrega del levantamiento topográfico (ejemplo)",
      impact: "low",
      owner_id: "MEM-EJ-001",
      response: null,
      review_on: null,
      version: 2,
    },
  ],
  [READ_ONLY_SAMPLE]: [
    {
      ...blank,
      id: "RSK-EJ-101",
      kind: "risk",
      status: "open",
      description: "Licencia de actividad pendiente (ejemplo)",
      impact: "high",
      owner_id: "MEM-EJ-003",
      response: "Consultar con el ayuntamiento (ejemplo).",
      review_on: "2027-02-01",
      version: 1,
    },
    {
      ...blank,
      id: "RSK-EJ-102",
      kind: "risk",
      status: "proposed",
      description: "Instalación eléctrica antigua (ejemplo)",
      impact: "medium",
      owner_id: null,
      response: null,
      review_on: null,
      version: 1,
    },
  ],
};

const SAMPLE_DECISIONS: Record<string, StoredDecision[]> = {
  "PRY-EJ-001": [
    {
      id: "DEC-EJ-001",
      summary: "Fachada de ladrillo visto (ejemplo)",
      decided_by: "Cliente (ejemplo)",
      decided_on: "2026-11-02",
      recorded_by: SAMPLE_USER,
      supersedes: null,
      superseded_by: "DEC-EJ-002",
    },
    {
      id: "DEC-EJ-002",
      summary: "Fachada de piedra (ejemplo)",
      decided_by: "Cliente (ejemplo)",
      decided_on: "2026-11-20",
      recorded_by: SAMPLE_USER,
      supersedes: "DEC-EJ-001",
      superseded_by: "DEC-EJ-003",
    },
    {
      id: "DEC-EJ-003",
      summary: "Fachada de piedra con zócalo de hormigón (ejemplo)",
      decided_by: "Dirección del estudio (ejemplo)",
      decided_on: "2026-12-01",
      recorded_by: SAMPLE_USER,
      supersedes: "DEC-EJ-002",
      superseded_by: null,
    },
    {
      id: "DEC-EJ-004",
      summary: "Carpintería exterior de madera (ejemplo)",
      decided_by: "Cliente (ejemplo)",
      decided_on: "2026-10-10",
      recorded_by: SAMPLE_USER,
      supersedes: null,
      superseded_by: null,
    },
  ],
  [READ_ONLY_SAMPLE]: [
    {
      id: "DEC-EJ-101",
      summary: "Mantener el escaparate original (ejemplo)",
      decided_by: "Cliente (ejemplo)",
      decided_on: "2026-09-15",
      recorded_by: SAMPLE_USER,
      supersedes: null,
      superseded_by: null,
    },
  ],
};

const FIELD_LABELS: Record<string, string> = {
  fields: "Cambios",
  kind: "Tipo",
  description: "Descripción",
  impact: "Impacto",
  owner_id: "Propietario",
  response: "Respuesta",
  review_on: "Fecha de revisión",
  reason: "Motivo",
  summary: "Qué se decidió",
  decided_by: "Quién decidió",
  decided_on: "Fecha de la decisión",
};

const TRANSITION_VERBS: Record<RiskAction, string> = {
  accept: "aceptar",
  dismiss: "descartar",
  close: "cerrar",
  occur: "marcar como ocurrido",
};

const fieldError = (field: string, reason: string) =>
  new ApiError(422, "invalid_field", `El campo «${FIELD_LABELS[field] ?? field}» no es válido: ${reason}.`, field);

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

/** The server's `required_text`: trimmed, storable and within the limit. */
function requiredText(field: string, value: unknown, limit: number): string {
  if (typeof value !== "string" || value.trim() === "") throw fieldError(field, "es obligatorio");
  const text = value.trim();
  if (UNSTORABLE.test(text)) throw fieldError(field, "contiene caracteres no permitidos");
  if (length(text) > limit) throw fieldError(field, `admite como máximo ${limit} caracteres`);
  return text;
}

function optionalText(field: string, value: unknown, limit: number): string | null {
  if (value === null || value === undefined || (typeof value === "string" && value.trim() === "")) return null;
  return requiredText(field, value, limit);
}

function isoDate(field: string, value: unknown): string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value.trim())) {
    throw fieldError(field, "debe ser una fecha con formato AAAA-MM-DD");
  }
  if (dateProblem(value) !== null) throw fieldError(field, "no es una fecha que exista");
  return value.trim();
}

const optionalDate = (field: string, value: unknown) => (value === null || value === undefined ? null : isoDate(field, value));

function oneOf<T extends string>(field: string, options: readonly T[], value: unknown): T {
  if (!isOneOf(options, value)) throw fieldError(field, `debe ser uno de: ${options.join(", ")}`);
  return value;
}

function owner(value: unknown, required: boolean, members: readonly Member[]): string | null {
  if ((value === null || value === undefined) && !required) return null;
  if (typeof value !== "string" || value.trim() === "") throw fieldError("owner_id", "es obligatorio");
  const id = value.trim();
  if (!members.some((m) => m.id === id && m.status !== "revoked")) throw fieldError("owner_id", "no es un miembro del estudio");
  return id;
}

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server, never the network. Each
 * call gives a fresh state. The sample person edits every sample but PRY-EJ-002, which is read only.
 */
export function createSampleRisksApi({ today = localToday() }: { today?: string } = {}): RisksApi {
  const risks = new Map<string, StoredRisk[]>();
  const decisions = new Map<string, StoredDecision[]>();
  let sequence = 0;

  const known = (code: string) => {
    if (!isSampleProject(code)) throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    if (!risks.has(code)) {
      risks.set(code, copy(SAMPLE_RISKS[code] ?? []));
      decisions.set(code, copy(SAMPLE_DECISIONS[code] ?? []));
    }
    return { risks: risks.get(code)!, decisions: decisions.get(code)! };
  };
  const canEdit = (code: string) => code !== READ_ONLY_SAMPLE;
  const checkEditor = (code: string) => {
    if (!canEdit(code)) {
      throw new ApiError(
        403,
        "forbidden",
        "No tienes permiso para modificar los riesgos ni las decisiones de este proyecto. Pueden hacerlo: Dirección de proyecto.",
      );
    }
  };

  const riskView = (code: string, stored: StoredRisk): Risk => {
    const editor = canEdit(code);
    const locked = stored.status === "closed" || stored.status === "dismissed";
    return {
      ...copy(stored),
      permissions: { can_edit: editor && !locked, actions: editor ? validActions(stored.kind, stored.status) : [] },
    };
  };
  const decisionView = (code: string, stored: StoredDecision): Decision => ({
    ...copy(stored),
    permissions: { can_supersede: canEdit(code) && stored.superseded_by === null },
  });

  const find = (code: string, id: string) => {
    const found = known(code).risks.find((r) => r.id === id);
    if (!found) throw new ApiError(404, "risk_not_found", "No existe el riesgo o la incidencia indicada en este proyecto.");
    return found;
  };
  const nextRiskId = () => `RSK-EJ-9${String(++sequence).padStart(2, "0")}`;
  const nextDecisionId = () => `DEC-EJ-9${String(++sequence).padStart(2, "0")}`;
  const invalidTransition = (status: RiskStatus, action: RiskAction) =>
    new ApiError(
      409,
      "invalid_transition",
      `No se puede ${TRANSITION_VERBS[action] ?? action} un elemento en estado «${STATUS_LABELS[status]}»: esa transición no está permitida.`,
    );

  return {
    list: async (code) => known(code).risks.map((r) => riskView(code, r)),

    create: async (code, input) => {
      const { risks: list } = known(code);
      checkEditor(code);
      const stored: StoredRisk = {
        ...blank,
        id: "",
        kind: oneOf("kind", RISK_KINDS, input.kind),
        status: "open",
        description: requiredText("description", input.description, TEXT_LIMIT),
        impact: oneOf("impact", IMPACTS, input.impact),
        owner_id: owner(input.owner_id, true, SAMPLE_MEMBERS),
        response: optionalText("response", input.response, TEXT_LIMIT),
        review_on: optionalDate("review_on", input.review_on),
        version: 1,
      };
      stored.id = nextRiskId();
      list.push(stored);
      return riskView(code, stored);
    },

    proposeFromAlert: async (code, alertCode) => {
      const { risks: list } = known(code);
      checkEditor(code);
      const alert = (SAMPLE_ALERTS[code] ?? []).find((a) => a.code === alertCode);
      if (!alert) {
        throw new ApiError(
          422,
          "unknown_alert",
          "La alerta indicada no está vigente en este proyecto: no se puede proponer un riesgo a partir de ella.",
        );
      }
      if (list.some((r) => r.origin_alert === alertCode && (r.status === "proposed" || r.status === "open"))) {
        throw new ApiError(
          409,
          "alert_already_proposed",
          "Esta alerta ya tiene un riesgo propuesto o abierto en el proyecto: revísalo en el registro en lugar de proponer otro.",
        );
      }
      const stored: StoredRisk = {
        ...blank,
        id: nextRiskId(),
        kind: "risk",
        status: "proposed",
        description: alert.message.trim().slice(0, TEXT_LIMIT),
        impact: alert.severity === "warning" ? "medium" : "low",
        owner_id: null,
        response: alert.suggestion.trim().slice(0, TEXT_LIMIT) || null,
        review_on: null,
        origin_alert: alert.code,
        version: 1,
      };
      list.push(stored);
      return riskView(code, stored);
    },

    edit: async (code, id, changes) => {
      const stored = find(code, id);
      checkEditor(code);
      if (stored.status === "closed" || stored.status === "dismissed") {
        throw new ApiError(
          409,
          "risk_locked",
          "El riesgo o la incidencia está cerrado o descartado: no se puede modificar. Si vuelve a hacer falta, registra uno nuevo.",
        );
      }
      if (!isObject(changes) || Object.keys(changes).length === 0) throw fieldError("fields", "no hay cambios que guardar");
      const update: Partial<StoredRisk> = {};
      for (const [field, value] of Object.entries(changes)) {
        if (field === "description") update.description = requiredText(field, value, TEXT_LIMIT);
        else if (field === "impact") update.impact = oneOf(field, IMPACTS, value);
        else if (field === "owner_id") update.owner_id = owner(value, stored.status !== "proposed", SAMPLE_MEMBERS);
        else if (field === "response") update.response = optionalText(field, value, TEXT_LIMIT);
        else if (field === "review_on") update.review_on = optionalDate(field, value);
        else throw fieldError(field, "no existe o no se puede editar aquí");
      }
      Object.assign(stored, update, { version: stored.version + 1 });
      return riskView(code, stored);
    },

    transition: async (code, id, { action, reason }) => {
      const { risks: list } = known(code);
      const stored = find(code, id);
      checkEditor(code);
      if (!isOneOf(RISK_ACTIONS, action) || !validActions(stored.kind, stored.status).includes(action)) {
        throw invalidTransition(stored.status, action);
      }
      if (action === "accept") {
        if (stored.owner_id === null) throw fieldError("owner_id", "asigna un propietario antes de aceptar el riesgo");
        Object.assign(stored, { status: "open", version: stored.version + 1 });
      } else if (action === "dismiss") {
        const text = requiredText("reason", reason, REASON_LIMIT);
        Object.assign(stored, { status: "dismissed", dismissal_reason: text, version: stored.version + 1 });
      } else if (action === "close") {
        Object.assign(stored, { status: "closed", version: stored.version + 1 });
      } else {
        const issue: StoredRisk = {
          ...copy(stored),
          id: nextRiskId(),
          kind: "issue",
          status: "open",
          origin_alert: null,
          dismissal_reason: null,
          from_risk_id: stored.id,
          issue_id: null,
          version: 1,
        };
        list.push(issue);
        Object.assign(stored, { status: "closed", issue_id: issue.id, version: stored.version + 1 });
      }
      return riskView(code, stored);
    },

    listDecisions: async (code) => known(code).decisions.map((d) => decisionView(code, d)),

    recordDecision: async (code, input) => {
      const { decisions: list } = known(code);
      checkEditor(code);
      const summary = requiredText("summary", input.summary, TEXT_LIMIT);
      const decidedBy = requiredText("decided_by", input.decided_by, DECIDED_BY_LIMIT);
      const decidedOn = isoDate("decided_on", input.decided_on);
      if (decidedOn > today) throw fieldError("decided_on", "no puede ser una fecha futura");
      let replaced: StoredDecision | undefined;
      if (input.supersedes !== undefined && input.supersedes !== null) {
        replaced = list.find((d) => d.id === input.supersedes);
        if (!replaced) throw new ApiError(404, "decision_not_found", "No existe la decisión indicada en este proyecto.");
        if (replaced.superseded_by !== null) {
          throw new ApiError(
            409,
            "decision_already_superseded",
            "Esa decisión ya fue sustituida por otra: sustituye la más reciente en su lugar.",
          );
        }
      }
      const stored: StoredDecision = {
        id: nextDecisionId(),
        summary,
        decided_by: decidedBy,
        decided_on: decidedOn,
        recorded_by: SAMPLE_USER,
        supersedes: replaced?.id ?? null,
        superseded_by: null,
      };
      if (replaced) replaced.superseded_by = stored.id;
      list.push(stored);
      return decisionView(code, stored);
    },

    members: async () => copy(SAMPLE_MEMBERS),

    alerts: async (code) => {
      known(code);
      return copy(SAMPLE_ALERTS[code] ?? []);
    },
  };
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function risksApiFor(code: string): RisksApi {
  return isSampleProject(code) ? createSampleRisksApi() : createRisksApi();
}
