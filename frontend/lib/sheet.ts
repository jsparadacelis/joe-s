/**
 * Project sheet (RGB-17a): read-only blocks and required fields of phase 1. The completeness is computed
 * by the API; this module only types the response, validates its shape and names things in Spanish.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { PHASES, type PhaseId } from "@/lib/phases";
import { PROJECT_TYPE_LABELS, SCALE_LABELS, type ProjectType, type Scale } from "@/lib/plan-settings";
import { TRAFFIC_LIGHT_LABEL, formatDate } from "@/lib/timing";

export type SheetBlockId =
  | "identification"
  | "engagement"
  | "governance"
  | "client_contact"
  | "timing"
  | "risk"
  | "information"
  | "status";

export type SheetFieldId =
  | "code"
  | "name"
  | "client"
  | "location"
  | "cadastral_reference"
  | "project_type"
  | "scale"
  | "scope_included"
  | "scope_excluded"
  | "contract_signed_on"
  | "sponsor"
  | "project_director"
  | "technical_lead"
  | "team"
  | "external_collaborators"
  | "contact"
  | "confirmed_plan"
  | "next_milestone"
  | "next_milestone_on"
  | "main_risk"
  | "risk_owner"
  | "repository_path"
  | "traffic_light";

/** Confirmed plan in the wire shape: weeks keyed by phase number ("1".."7"). */
export interface PlanValue {
  weeks_by_phase: Record<string, number>;
  total: number;
}

export interface SheetField {
  field: SheetFieldId;
  required: boolean;
  value: string | PlanValue | null;
  /** `scoring`: preloaded from the opportunity, the plan or the scoring; `auto`: system; `manual`: typed by a person. */
  source: "scoring" | "auto" | "manual";
}

export interface SheetBlockData {
  block: SheetBlockId;
  filled: number;
  required: number;
  complete: boolean;
  fields: SheetField[];
}

export interface ProjectSheet {
  code: string;
  phase: number;
  completion: { filled: number; required: number; percent: number };
  /** Version of the frozen sheet once the project is past phase 1; `null` while it is still editable. */
  frozen_version: number | null;
  /** Computed by the server from the person's authority and the project phase. */
  permissions: { can_edit: boolean; can_promote: boolean };
  blocks: SheetBlockData[];
}

export const BLOCK_LABELS: Record<SheetBlockId, string> = {
  identification: "Identificación",
  engagement: "Encargo",
  governance: "Gobierno",
  client_contact: "Cliente",
  timing: "Tiempo",
  risk: "Riesgo",
  information: "Información",
  status: "Estado",
};

export const FIELD_LABELS: Record<SheetFieldId, string> = {
  code: "Código",
  name: "Nombre",
  client: "Cliente",
  location: "Ubicación",
  cadastral_reference: "Referencia catastral",
  project_type: "Tipología",
  scale: "Escala",
  scope_included: "Alcance incluido",
  scope_excluded: "Alcance excluido",
  contract_signed_on: "Fecha de firma del contrato",
  sponsor: "Promotor",
  project_director: "Dirección del proyecto",
  technical_lead: "Responsable técnico",
  team: "Equipo",
  external_collaborators: "Colaboradores externos",
  contact: "Contacto del cliente",
  confirmed_plan: "Plan confirmado",
  next_milestone: "Próximo hito",
  next_milestone_on: "Fecha del próximo hito",
  main_risk: "Riesgo principal",
  risk_owner: "Responsable del riesgo",
  repository_path: "Ruta del repositorio",
  traffic_light: "Semáforo",
};

/** Spanish names; an unknown id (a newer API) comes back as given. */
export const blockLabel = (id: SheetBlockId): string => BLOCK_LABELS[id] ?? id;
export const fieldLabel = (id: SheetFieldId): string => FIELD_LABELS[id] ?? id;

export const weeksText = (weeks: number): string => `${weeks} ${weeks === 1 ? "semana" : "semanas"}`;

// Resolved on each call, not at module load: `@/lib/projects` imports this module and `@/lib/timing` imports
// `@/lib/projects`, so a top-level table could catch TRAFFIC_LIGHT_LABEL before it is defined.
const enumLabels = (field: SheetFieldId): Record<string, string> | undefined =>
  field === "project_type" ? PROJECT_TYPE_LABELS : field === "scale" ? SCALE_LABELS : field === "traffic_light" ? TRAFFIC_LIGHT_LABEL : undefined;

/** Dates travel as ISO yyyy-mm-dd and are shown as dd/mm/aaaa, like the portfolio. */
const DATE_FIELDS: ReadonlySet<SheetFieldId> = new Set(["contract_signed_on", "next_milestone_on"]);

/** Spanish text of a field value; `null` when the field is empty. */
export function sheetValueText({ field, value }: SheetField): string | null {
  if (value === null) return null;
  if (typeof value === "object") return weeksText(value.total);
  if (DATE_FIELDS.has(field)) return formatDate(value);
  return enumLabels(field)?.[value] ?? value;
}

/** Cadastral reference of a sheet (live or frozen v1); empty string when it has none. */
export function sheetCadastralReference(sheet: ProjectSheet): string {
  const field = sheet.blocks.flatMap((b) => b.fields).find((f) => f.field === "cadastral_reference");
  return typeof field?.value === "string" ? field.value : "";
}

/** The confirmed plan as seven rows in phase order. */
export function planBreakdown(plan: PlanValue): { phase: PhaseId; name: string; weeks: number }[] {
  return PHASES.filter((p) => p.id >= 1).map((p) => ({ phase: p.id, name: p.name, weeks: plan.weeks_by_phase[String(p.id)] }));
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function isValidSheet(body: unknown): body is ProjectSheet {
  if (!isObject(body) || typeof body.code !== "string" || typeof body.phase !== "number") return false;
  const { completion, blocks } = body;
  if (!isObject(completion) || typeof completion.filled !== "number" || typeof completion.required !== "number" || typeof completion.percent !== "number") {
    return false;
  }
  const { permissions, frozen_version } = body;
  if (!isObject(permissions) || typeof permissions.can_edit !== "boolean" || typeof permissions.can_promote !== "boolean") return false;
  if (frozen_version !== null && typeof frozen_version !== "number") return false;
  return Array.isArray(blocks) && blocks.every((b) => isObject(b) && typeof b.block === "string" && Array.isArray(b.fields));
}

function checkedSheet(body: unknown): ProjectSheet {
  if (!isValidSheet(body)) {
    throw new ApiError(200, "invalid_sheet_response", "La respuesta de la ficha no es válida. Inténtalo de nuevo.");
  }
  return body;
}

export async function fetchProjectSheet(code: string, request: ApiRequest = defaultRequest): Promise<ProjectSheet> {
  return checkedSheet(await request<unknown>(`/api/projects/${encodeURIComponent(code)}/sheet`));
}

/** Body of `PUT /api/projects/{code}/sheet` (RGB-17b): any subset of manual fields and/or a recalculated plan. */
export interface SheetUpdate {
  fields?: Partial<Record<SheetFieldId, string>>;
  plan?: { project_type: ProjectType; scale: Scale; weeks: number[] };
}

/** Saves a partial update and returns the whole sheet, so the screen refreshes without another call. */
export async function saveProjectSheet(code: string, body: SheetUpdate, request: ApiRequest = defaultRequest): Promise<ProjectSheet> {
  return checkedSheet(await request<unknown>(`/api/projects/${encodeURIComponent(code)}/sheet`, { method: "PUT", body }));
}

/** Answer of `POST /api/projects/{code}/sheet/promote`: the transition and the frozen sheet. */
export interface PromoteResult {
  code: string;
  action: "promote";
  previous_phase: number;
  current_phase: number;
  frozen_version: number;
  sheet: ProjectSheet;
}

/** Promotes the project to Briefing and freezes the sheet as version 1; 403, 404, 409 and 422 come as ApiError. */
export async function promoteProjectSheet(code: string, request: ApiRequest = defaultRequest): Promise<PromoteResult> {
  const body = await request<unknown>(`/api/projects/${encodeURIComponent(code)}/sheet/promote`, { method: "POST" });
  if (!isObject(body)) throw new ApiError(200, "invalid_sheet_response", "La respuesta de la ficha no es válida. Inténtalo de nuevo.");
  return { ...(body as unknown as PromoteResult), sheet: checkedSheet(body.sheet) };
}

export type FieldInputKind = "text" | "textarea" | "date";

const INPUT_KINDS: Partial<Record<SheetFieldId, FieldInputKind>> = {
  cadastral_reference: "text",
  scope_included: "textarea",
  scope_excluded: "textarea",
  contract_signed_on: "date",
  sponsor: "text",
  project_director: "text",
  technical_lead: "text",
  team: "text",
  external_collaborators: "text",
  contact: "text",
  main_risk: "textarea",
  risk_owner: "text",
  repository_path: "text",
};

/** Input control of a manual field; `null` for what is not edited as a plain field (automatic, scoring or plan). */
export const fieldInputKind = (id: SheetFieldId): FieldInputKind | null => INPUT_KINDS[id] ?? null;
