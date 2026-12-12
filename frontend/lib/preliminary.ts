/**
 * Preliminary package (RGB-35): client of `/api/projects/{code}/preliminary-package`, the exit deliverable of phase 3
 * (Anteproyecto). The server decides permissions, completeness and what is valid; this module types the contract, checks
 * the shape of the answers, names things in Spanish and replicates the server validation so the person sees the mistake
 * next to the field before sending. It also holds a simulated API for the fictitious `PRY-EJ-*` samples.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { isSampleProject } from "@/lib/projects";

export const PACKAGE_FIELD_IDS = ["alternatives", "target_cost", "materiality_links", "client_approval"] as const;
export type PackageFieldId = (typeof PACKAGE_FIELD_IDS)[number];

export const PACKAGE_FIELD_LABELS: Record<PackageFieldId, string> = {
  alternatives: "Alternativas estudiadas",
  target_cost: "Coste objetivo",
  materiality_links: "Materialidad e imágenes",
  client_approval: "Aprobación del cliente",
};

/** Spanish name of a point; an unknown id comes back as given. */
export const packageFieldLabel = (id: PackageFieldId): string => PACKAGE_FIELD_LABELS[id] ?? id;

export interface ClientApprovalRecord {
  /** AAAA-MM-DD, typed in by a person. */
  date: string;
  /** Who recorded it: set by the server from the session, never sent by the client. */
  registered_by: string;
}

export interface PreliminaryFields {
  alternatives: string[];
  target_cost: number | null;
  materiality_links: string[];
  client_approval: ClientApprovalRecord | null;
}

export interface PreliminaryCompleteness {
  /** Spanish labels of the points still missing, in display order. */
  missing: string[];
  alternatives_studied: boolean;
  target_cost_set: boolean;
  materiality_links_added: boolean;
  client_approval_recorded: boolean;
  complete: boolean;
}

export interface PreliminaryPackage {
  code: string;
  phase: number;
  /** `1` for the frozen version (phase > 3); `null` while it is a live draft. */
  frozen_version: number | null;
  fields: PreliminaryFields;
  completeness: PreliminaryCompleteness;
  /** Computed by the server; the front does not know roles. */
  permissions: { can_edit: boolean; can_promote: boolean };
}

/** Body of `PUT .../preliminary-package`: only the points that change; `[]` or `null` clears one. */
export interface PreliminaryUpdate {
  fields: {
    alternatives?: string[];
    target_cost?: number | null;
    materiality_links?: string[];
    client_approval?: { date: string } | null;
  };
}

export interface PromotePreliminaryResult {
  code: string;
  action: "promote";
  previous_phase: number;
  current_phase: number;
  frozen_version: number;
  package: PreliminaryPackage;
}

const INVALID_MESSAGE = "La respuesta del paquete de anteproyecto no es válida. Inténtalo de nuevo.";
const invalidResponse = () => new ApiError(200, "invalid_preliminary_response", INVALID_MESSAGE);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function isValidPackage(body: unknown): body is PreliminaryPackage {
  if (!isObject(body) || typeof body.code !== "string" || typeof body.phase !== "number") return false;
  const { fields, completeness, permissions, frozen_version } = body;
  if (frozen_version !== null && typeof frozen_version !== "number") return false;
  if (!isObject(fields) || !Array.isArray(fields.alternatives) || !Array.isArray(fields.materiality_links)) return false;
  if (!isObject(completeness) || !Array.isArray(completeness.missing)) return false;
  return isObject(permissions) && typeof permissions.can_edit === "boolean" && typeof permissions.can_promote === "boolean";
}

function checkedPackage(body: unknown): PreliminaryPackage {
  if (!isValidPackage(body)) throw invalidResponse();
  return body;
}

const packagePath = (code: string) => `/api/projects/${encodeURIComponent(code)}/preliminary-package`;

export async function getPreliminaryPackage(code: string, request: ApiRequest = defaultRequest): Promise<PreliminaryPackage> {
  return checkedPackage(await request<unknown>(packagePath(code), { method: "GET" }));
}

/** Saves the changed points and returns the whole package, with the checklist and permissions recalculated. */
export async function savePreliminaryPackage(
  code: string,
  update: PreliminaryUpdate,
  request: ApiRequest = defaultRequest,
): Promise<PreliminaryPackage> {
  return checkedPackage(await request<unknown>(packagePath(code), { method: "PUT", body: update }));
}

/** Promotes to Proyecto básico and freezes the package as version 1; 403, 404, 409 and 422 come as ApiError. */
export async function promotePreliminaryPackage(code: string, request: ApiRequest = defaultRequest): Promise<PromotePreliminaryResult> {
  const body = await request<unknown>(`${packagePath(code)}/promote`, { method: "POST" });
  if (!isObject(body) || typeof body.current_phase !== "number" || typeof body.previous_phase !== "number") throw invalidResponse();
  return { ...(body as unknown as PromotePreliminaryResult), package: checkedPackage(body.package) };
}

// --- Client validation (mirrors the server; the server rules) ---

const MAX_ITEMS = 20;
const MAX_ALTERNATIVE = 500;
const MAX_LINK = 2000;
const MAX_COST = 1_000_000_000;
const COST_MESSAGE = "El coste objetivo debe ser un número en euros mayor que 0, con punto decimal y hasta 2 decimales.";
const COST_MAX_MESSAGE = "El coste objetivo no puede superar 1.000.000.000 €.";
const DATE_MESSAGE = "La fecha de aprobación debe ser una fecha real con el formato AAAA-MM-DD, entre los años 2000 y 2100.";
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;

/** One entry per line: trimmed, blank lines dropped, order kept. */
export function parseLines(draft: string): string[] {
  return draft
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
}

function costProblem(trimmed: string): string | null {
  if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) return COST_MESSAGE;
  const value = Number(trimmed);
  if (value <= 0) return COST_MESSAGE;
  return value > MAX_COST ? COST_MAX_MESSAGE : null;
}

function isRealDate(trimmed: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(trimmed);
  if (!match) return false;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  if (year < 2000 || year > 2100) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

/** http or https, with a host, and no spaces: the same rule as the server. */
function isWebLink(link: string): boolean {
  if (/\s/.test(link) || !/^https?:\/\/[^/?#\s]/i.test(link)) return false;
  try {
    const url = new URL(link);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "";
  } catch {
    return false;
  }
}

function listProblem(id: "alternatives" | "materiality_links", items: string[]): string | null {
  const label = PACKAGE_FIELD_LABELS[id];
  const limit = id === "alternatives" ? MAX_ALTERNATIVE : MAX_LINK;
  if (items.length > MAX_ITEMS) return `«${label}» admite como máximo ${MAX_ITEMS} líneas.`;
  for (const item of items) {
    if (UNSTORABLE.test(item)) return `«${label}» contiene caracteres no válidos.`;
    if (Array.from(item).length > limit) return `Cada línea de «${label}» puede tener como máximo ${limit} caracteres.`;
    if (id === "materiality_links" && !isWebLink(item)) {
      return `Cada línea de «${label}» debe ser un enlace que empiece por http:// o https:// e incluya el dominio.`;
    }
  }
  return null;
}

/** `null` when the draft is valid; otherwise the Spanish message for the point. A blank draft clears the point. */
export function validatePreliminaryField(id: PackageFieldId, draft: string): string | null {
  if (id === "alternatives" || id === "materiality_links") return listProblem(id, parseLines(draft));
  const trimmed = draft.trim();
  if (trimmed === "") return null;
  if (id === "target_cost") return costProblem(trimmed);
  return isRealDate(trimmed) ? null : DATE_MESSAGE;
}

/** The number to send for a cost draft; `null` when blank or invalid. */
export function parseCost(draft: string): number | null {
  const trimmed = draft.trim();
  if (trimmed === "" || costProblem(trimmed) !== null) return null;
  return Number(trimmed);
}

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface PreliminaryApi {
  get(code: string): Promise<PreliminaryPackage>;
  save(code: string, update: PreliminaryUpdate): Promise<PreliminaryPackage>;
  promote(code: string): Promise<PromotePreliminaryResult>;
}

export function createPreliminaryApi(request: ApiRequest = defaultRequest): PreliminaryApi {
  return {
    get: (code) => getPreliminaryPackage(code, request),
    save: (code, update) => savePreliminaryPackage(code, update, request),
    promote: (code) => promotePreliminaryPackage(code, request),
  };
}

const SAMPLE_USER = "usuario-ejemplo";
const PRELIMINARY_PHASE = 3;

/** Fictitious content of the samples. PRY-EJ-001 is in phase 3 with half the points filled in. */
const SAMPLE_LIVE: Record<string, PreliminaryFields> = {
  "PRY-EJ-001": {
    alternatives: ["Vivienda en una planta con patio (ejemplo)", "Vivienda en dos plantas (ejemplo)"],
    target_cost: null,
    materiality_links: ["https://ejemplo.example/anteproyecto/materialidad"],
    client_approval: null,
  },
};

const SAMPLE_FROZEN: PreliminaryFields = {
  alternatives: ["Alternativa A (ejemplo)", "Alternativa B (ejemplo)"],
  target_cost: 420000,
  materiality_links: ["https://ejemplo.example/anteproyecto/carpeta"],
  client_approval: { date: "2026-06-15", registered_by: SAMPLE_USER },
};

/** Current phase of each sample, as in `lib/projects`. */
const SAMPLE_PHASES: Record<string, number> = {
  "PRY-EJ-001": 3,
  "PRY-EJ-002": 0,
  "PRY-EJ-003": 6,
  "PRY-EJ-004": 2,
  "PRY-EJ-005": 5,
  "PRY-EJ-006": 4,
  "PRY-EJ-007": 0,
};

function completenessOf(fields: PreliminaryFields): PreliminaryCompleteness {
  const met = {
    alternatives: fields.alternatives.length > 0,
    target_cost: fields.target_cost !== null && fields.target_cost > 0,
    materiality_links: fields.materiality_links.length > 0,
    client_approval: fields.client_approval !== null,
  };
  const missing = PACKAGE_FIELD_IDS.filter((id) => !met[id]).map((id) => PACKAGE_FIELD_LABELS[id]);
  return {
    missing,
    alternatives_studied: met.alternatives,
    target_cost_set: met.target_cost,
    materiality_links_added: met.materiality_links,
    client_approval_recorded: met.client_approval,
    complete: missing.length === 0,
  };
}

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

const fieldError = (id: string, reason: string) =>
  new ApiError(422, "invalid_field", `El campo «${PACKAGE_FIELD_LABELS[id as PackageFieldId] ?? id}» no es válido: ${reason}`, id);

/** The server's validation of a `PUT` body, for the simulated API. */
function validatedUpdate(update: unknown): Partial<PreliminaryFields> {
  const fields = isObject(update) ? update.fields : undefined;
  if (!isObject(fields) || Object.keys(fields).length === 0) {
    throw new ApiError(422, "invalid_request", "La petición debe incluir «fields» (un objeto) con los cambios del paquete de anteproyecto.");
  }
  const result: Partial<PreliminaryFields> = {};
  for (const [id, value] of Object.entries(fields)) {
    if (id === "alternatives" || id === "materiality_links") {
      if (value !== null && (!Array.isArray(value) || !value.every((item) => typeof item === "string"))) {
        throw fieldError(id, "debe ser una lista de textos.");
      }
      const items = ((value as string[] | null) ?? []).map((item) => item.trim()).filter((item) => item !== "");
      const problem = listProblem(id, items);
      if (problem) throw fieldError(id, problem);
      result[id] = items;
    } else if (id === "target_cost") {
      if (value !== null && (typeof value !== "number" || costProblem(String(value)) !== null)) {
        throw fieldError(id, "debe ser un número en euros, mayor que 0, de hasta 1.000.000.000 y con como máximo 2 decimales.");
      }
      result.target_cost = value as number | null;
    } else if (id === "client_approval") {
      if (value === null) {
        result.client_approval = null;
        continue;
      }
      const keys = isObject(value) ? Object.keys(value) : [];
      const date = isObject(value) ? value.date : undefined;
      if (keys.length !== 1 || typeof date !== "string" || !isRealDate(date.trim())) {
        throw fieldError(id, "debe ser un objeto con solo la fecha (AAAA-MM-DD, entre 2000 y 2100).");
      }
      result.client_approval = { date: date.trim(), registered_by: SAMPLE_USER };
    } else {
      throw new ApiError(422, "unknown_field", `El campo «${id}» no existe o no se puede editar aquí.`, id);
    }
  }
  return result;
}

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server, never the network. Each
 * call gives a fresh state; the sample person is the project director of every sample.
 */
export function createSamplePreliminaryApi(): PreliminaryApi {
  const live = new Map<string, PreliminaryFields>(Object.entries(copy(SAMPLE_LIVE)));
  const phases = new Map<string, number>(Object.entries(SAMPLE_PHASES));
  const frozen = new Map<string, PreliminaryFields>();

  const view = (code: string): PreliminaryPackage => {
    const phase = phases.get(code);
    if (phase === undefined) throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    if (phase < PRELIMINARY_PHASE) {
      throw new ApiError(
        404,
        "package_not_found",
        "El proyecto aún no tiene paquete de anteproyecto: se prepara en la fase 3 (Anteproyecto).",
      );
    }
    if (phase > PRELIMINARY_PHASE) {
      const fields = copy(frozen.get(code) ?? SAMPLE_FROZEN);
      return { code, phase, frozen_version: 1, fields, completeness: completenessOf(fields), permissions: { can_edit: false, can_promote: false } };
    }
    const fields = copy(live.get(code) ?? { alternatives: [], target_cost: null, materiality_links: [], client_approval: null });
    const completeness = completenessOf(fields);
    return { code, phase, frozen_version: null, fields, completeness, permissions: { can_edit: true, can_promote: completeness.complete } };
  };

  const notEditable = () =>
    new ApiError(409, "package_not_editable", "El paquete de anteproyecto solo se puede editar o promover mientras el proyecto está en la fase 3.");

  return {
    get: async (code) => view(code),
    save: async (code, update) => {
      if (view(code).phase !== PRELIMINARY_PHASE) throw notEditable();
      const changes = validatedUpdate(update);
      live.set(code, { ...view(code).fields, ...changes });
      return view(code);
    },
    promote: async (code) => {
      const current = view(code);
      if (current.phase !== PRELIMINARY_PHASE) throw notEditable();
      const { missing } = current.completeness;
      if (missing.length > 0) {
        const count = missing.length === 1 ? "falta 1 requisito." : `faltan ${missing.length} requisitos.`;
        throw new ApiError(422, "incomplete_deliverable", `El paquete de anteproyecto no está listo para promover: ${count}`, undefined, missing);
      }
      frozen.set(code, current.fields);
      phases.set(code, PRELIMINARY_PHASE + 1);
      const pkg = view(code);
      return { code, action: "promote", previous_phase: PRELIMINARY_PHASE, current_phase: pkg.phase, frozen_version: 1, package: pkg };
    },
  };
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function preliminaryApiFor(code: string): PreliminaryApi {
  return isSampleProject(code) ? createSamplePreliminaryApi() : createPreliminaryApi();
}
