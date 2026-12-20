/**
 * Deliverables (RGB-36): client of `/api/projects/{code}/deliverables`, the project's working documents with their
 * documentary lifecycle. The server decides permissions (`can_edit` and the allowed `actions`); this module types the
 * contract, checks the shape of the answers, names the states and actions in Spanish, mirrors the server validation so
 * the person sees the mistake next to the field, and holds a simulated API for the fictitious `PRY-EJ-*` samples.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { PHASES, type PhaseId } from "@/lib/phases";
import { isSampleProject } from "@/lib/projects";

export const DOCUMENT_STATUSES = [
  "draft",
  "in_review",
  "approved",
  "issued",
  "corrected",
  "final",
  "archived",
] as const;
export type DocumentStatus = (typeof DOCUMENT_STATUSES)[number];

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  draft: "Borrador",
  in_review: "En revisión",
  approved: "Aprobado",
  issued: "Emitido",
  corrected: "Subsanado",
  final: "Final",
  archived: "Archivado",
};

export const DELIVERABLE_ACTIONS = [
  "submit",
  "return_to_draft",
  "approve",
  "issue",
  "correct",
  "finalize",
  "archive",
] as const;
export type DeliverableAction = (typeof DELIVERABLE_ACTIONS)[number];

export const ACTION_LABELS: Record<DeliverableAction, string> = {
  submit: "Enviar a revisión",
  return_to_draft: "Devolver a borrador",
  approve: "Aprobar",
  issue: "Emitir",
  correct: "Subsanar",
  finalize: "Pasar a final",
  archive: "Archivar",
};

/** Valid transitions of each state, in the server's order. */
export const TRANSITIONS_BY_STATUS: Record<DocumentStatus, readonly DeliverableAction[]> = {
  draft: ["submit", "archive"],
  in_review: ["return_to_draft", "approve", "archive"],
  approved: ["issue", "archive"],
  issued: ["correct", "finalize"],
  corrected: ["submit"],
  final: ["archive"],
  archived: [],
};

/** Who performs each act, as the central policy resolves it on the server. */
type ActionPermission = "edit" | "approve" | "issue";
const ACTION_PERMISSION: Record<DeliverableAction, ActionPermission> = {
  submit: "edit",
  return_to_draft: "edit",
  approve: "approve",
  issue: "issue",
  correct: "edit",
  finalize: "edit",
  archive: "edit",
};

/** Why an action is disabled when the server did not grant it. */
export const ACTION_REASONS: Record<DeliverableAction, string> = {
  submit: "Solo el equipo que edita el proyecto puede enviarlo a revisión.",
  return_to_draft: "Solo el equipo que edita el proyecto puede devolverlo a borrador.",
  approve: "Solo el líder técnico de este proyecto puede aprobar.",
  issue: "Solo el firmante habilitado de este proyecto puede emitir.",
  correct: "Solo el equipo que edita el proyecto puede subsanarlo.",
  finalize: "Solo el equipo que edita el proyecto puede pasarlo a final.",
  archive: "Solo el equipo que edita el proyecto puede archivarlo.",
};

export const EDIT_REASON = "Solo el equipo que edita el proyecto puede modificar este entregable.";

const LOCKED_STATUSES = new Set<DocumentStatus>(["issued", "final", "archived"]);

/** Why a document cannot be edited, or `null` while it is a working copy. */
export function lockReason(status: DocumentStatus): string | null {
  if (status === "issued") {
    return "El entregable está emitido: el contenido queda congelado y no se puede modificar. Para corregirlo, abre una versión nueva subsanándolo.";
  }
  if (status === "final") return "El entregable está en estado final: no se puede modificar.";
  if (status === "archived") return "El entregable está archivado: no se puede modificar.";
  return null;
}

/** «3 · Anteproyecto»; an unknown number comes back as given. */
export function phaseLabel(phase: number): string {
  const found = PHASES[phase as PhaseId];
  return found ? `${found.id} · ${found.name}` : String(phase);
}

export interface DeliverablePermissions {
  /** Computed by the server: the person may edit name and link. */
  can_edit: boolean;
  /** Transitions the server grants for the current state; the client never decides. */
  actions: DeliverableAction[];
}

export interface Deliverable {
  id: string;
  name: string;
  phase: number;
  status: DocumentStatus;
  version: number;
  author: string;
  reviewer: string | null;
  approver: string | null;
  signatory: string | null;
  /** ISO date-time of the issue, or `null` while it is not issued. */
  issued_at: string | null;
  folder_link: string;
  /** Computed by the server for the person asking. */
  permissions: DeliverablePermissions;
}

/** Body of `POST .../deliverables`: the server assigns the phase (the project's current one) and the author. */
export interface DeliverableCreate {
  name: string;
  folder_link: string;
}

/** Body of `PATCH .../deliverables/{id}`: only name and the official folder link can change. */
export interface DeliverableEdit {
  name?: string;
  folder_link?: string;
}

const INVALID_MESSAGE = "La respuesta de los entregables no es válida. Inténtalo de nuevo.";
const invalidResponse = () => new ApiError(200, "invalid_deliverables_response", INVALID_MESSAGE);

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isStatus = (value: unknown): value is DocumentStatus =>
  typeof value === "string" && (DOCUMENT_STATUSES as readonly string[]).includes(value);

const isAction = (value: unknown): value is DeliverableAction =>
  typeof value === "string" && (DELIVERABLE_ACTIONS as readonly string[]).includes(value);

const isNullableString = (value: unknown): value is string | null => value === null || typeof value === "string";

function isDeliverable(value: unknown): value is Deliverable {
  if (!isObject(value)) return false;
  if (typeof value.id !== "string" || typeof value.name !== "string" || typeof value.folder_link !== "string") return false;
  if (typeof value.phase !== "number" || !isStatus(value.status)) return false;
  if (typeof value.version !== "number" || !Number.isInteger(value.version) || value.version < 1) return false;
  if (typeof value.author !== "string") return false;
  if (!isNullableString(value.reviewer) || !isNullableString(value.approver) || !isNullableString(value.signatory)) return false;
  if (!isNullableString(value.issued_at)) return false;
  const { permissions } = value;
  if (!isObject(permissions) || typeof permissions.can_edit !== "boolean") return false;
  return Array.isArray(permissions.actions) && permissions.actions.every(isAction);
}

function checkedDeliverable(body: unknown): Deliverable {
  if (!isDeliverable(body)) throw invalidResponse();
  return body;
}

function checkedList(body: unknown): Deliverable[] {
  if (!Array.isArray(body) || !body.every(isDeliverable)) throw invalidResponse();
  return body;
}

const deliverablesPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/deliverables`;
const deliverablePath = (code: string, id: string) => `${deliverablesPath(code)}/${encodeURIComponent(id)}`;

export async function fetchDeliverables(code: string, request: ApiRequest = defaultRequest): Promise<Deliverable[]> {
  return checkedList(await request<unknown>(deliverablesPath(code), { method: "GET" }));
}

export async function createDeliverable(
  code: string,
  input: DeliverableCreate,
  request: ApiRequest = defaultRequest,
): Promise<Deliverable> {
  return checkedDeliverable(await request<unknown>(deliverablesPath(code), { method: "POST", body: input }));
}

/** Saves the changed fields and returns the whole deliverable, with permissions recalculated by the server. */
export async function editDeliverable(
  code: string,
  id: string,
  changes: DeliverableEdit,
  request: ApiRequest = defaultRequest,
): Promise<Deliverable> {
  return checkedDeliverable(await request<unknown>(deliverablePath(code, id), { method: "PATCH", body: changes }));
}

/** Moves the document through its lifecycle; 403, 404, 409 and 422 come as ApiError. */
export async function transitionDeliverable(
  code: string,
  id: string,
  action: DeliverableAction,
  request: ApiRequest = defaultRequest,
): Promise<Deliverable> {
  return checkedDeliverable(
    await request<unknown>(`${deliverablePath(code, id)}/transitions`, { method: "POST", body: { action } }),
  );
}

// --- Client validation (mirrors the server; the server rules) ---

export const NAME_LIMIT = 300;
const UNSTORABLE = /\u0000|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;

/** http or https, with a host, and no spaces: the same rule as the server. */
export function isWebLink(link: string): boolean {
  if (/\s/.test(link) || !/^https?:\/\/[^/?#\s]/i.test(link)) return false;
  try {
    const url = new URL(link);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname !== "";
  } catch {
    return false;
  }
}

/** `null` when the name is valid; otherwise the Spanish message. */
export function validateDeliverableName(draft: string): string | null {
  const name = draft.trim();
  if (name === "") return "El nombre es obligatorio.";
  if (UNSTORABLE.test(name)) return "El nombre contiene caracteres no válidos.";
  if (Array.from(name).length > NAME_LIMIT) return `El nombre admite como máximo ${NAME_LIMIT} caracteres.`;
  return null;
}

/** `null` when the folder link is valid; otherwise the Spanish message. */
export function validateDeliverableLink(draft: string): string | null {
  const link = draft.trim();
  if (link === "") return "El enlace es obligatorio.";
  return isWebLink(link) ? null : "El enlace debe empezar por http:// o https:// e incluir el dominio.";
}

// --- The API the screen talks to: HTTP for real projects, simulated for the PRY-EJ samples ---

export interface DeliverablesApi {
  list(code: string): Promise<Deliverable[]>;
  create(code: string, input: DeliverableCreate): Promise<Deliverable>;
  edit(code: string, id: string, changes: DeliverableEdit): Promise<Deliverable>;
  transition(code: string, id: string, action: DeliverableAction): Promise<Deliverable>;
}

export function createDeliverablesApi(request: ApiRequest = defaultRequest): DeliverablesApi {
  return {
    list: (code) => fetchDeliverables(code, request),
    create: (code, input) => createDeliverable(code, input, request),
    edit: (code, id, changes) => editDeliverable(code, id, changes, request),
    transition: (code, id, action) => transitionDeliverable(code, id, action, request),
  };
}

const SAMPLE_USER = "usuario-ejemplo";
const SAMPLE_CODES = new Set([
  "PRY-EJ-001",
  "PRY-EJ-002",
  "PRY-EJ-003",
  "PRY-EJ-004",
  "PRY-EJ-005",
  "PRY-EJ-006",
  "PRY-EJ-007",
]);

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

interface SampleActor {
  editor: boolean;
  approver: boolean;
  issuer: boolean;
}

/**
 * Fictitious person of each sample: in PRY-EJ-001 it is the project director (edits, cannot approve or issue); in
 * PRY-EJ-003 and PRY-EJ-005 it is a sole practitioner (technical lead and licensed signatory too), so the issue flow
 * can be tried. The other samples are read-only lists.
 */
const SAMPLE_ACTORS: Record<string, SampleActor> = {
  "PRY-EJ-001": { editor: true, approver: false, issuer: false },
  "PRY-EJ-003": { editor: true, approver: true, issuer: true },
  "PRY-EJ-005": { editor: true, approver: true, issuer: true },
};
const SAMPLE_READER: SampleActor = { editor: false, approver: false, issuer: false };

type SampleDocument = Omit<Deliverable, "permissions">;

const SAMPLE_DOCUMENTS: Record<string, readonly SampleDocument[]> = {
  "PRY-EJ-001": [
    {
      id: "DLV-EJ-001-1",
      name: "Memoria descriptiva (ejemplo)",
      phase: 3,
      status: "draft",
      version: 1,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-001/memoria",
    },
    {
      id: "DLV-EJ-001-2",
      name: "Planos de planta (ejemplo)",
      phase: 3,
      status: "in_review",
      version: 1,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-001/planos",
    },
    {
      id: "DLV-EJ-001-3",
      name: "Estudio geotécnico (ejemplo)",
      phase: 3,
      status: "approved",
      version: 1,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-001/geotecnia",
    },
    {
      id: "DLV-EJ-001-4",
      name: "Presupuesto de obra (ejemplo)",
      phase: 3,
      status: "issued",
      version: 2,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-10-02T09:30:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-001/presupuesto",
    },
  ],
  "PRY-EJ-003": [
    {
      id: "DLV-EJ-003-1",
      name: "Certificado final de obra (ejemplo)",
      phase: 6,
      status: "draft",
      version: 1,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/certificado",
    },
    {
      id: "DLV-EJ-003-2",
      name: "Mediciones y presupuesto (ejemplo)",
      phase: 6,
      status: "in_review",
      version: 1,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/mediciones",
    },
    {
      id: "DLV-EJ-003-3",
      name: "Plan de seguridad y salud (ejemplo)",
      phase: 6,
      status: "approved",
      version: 1,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/seguridad",
    },
    {
      id: "DLV-EJ-003-4",
      name: "Memoria de obra (ejemplo)",
      phase: 6,
      status: "issued",
      version: 2,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-11-20T12:00:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/memoria-obra",
    },
    {
      id: "DLV-EJ-003-5",
      name: "Libro del edificio (ejemplo)",
      phase: 6,
      status: "corrected",
      version: 2,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/libro-edificio",
    },
    {
      id: "DLV-EJ-003-6",
      name: "Dirección de obra (ejemplo)",
      phase: 6,
      status: "final",
      version: 3,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-09-15T08:00:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/direccion-obra",
    },
    {
      id: "DLV-EJ-003-7",
      name: "Estudio previo (ejemplo)",
      phase: 6,
      status: "archived",
      version: 1,
      author: SAMPLE_USER,
      reviewer: null,
      approver: null,
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-003/estudio-previo",
    },
  ],
  "PRY-EJ-005": [
    {
      // Corrected after the municipal requirement of RGB-37 (v1 issued, v2 issued again and final).
      id: "DLV-EJ-005-0",
      name: "Proyecto básico (ejemplo)",
      phase: 4,
      status: "final",
      version: 2,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-07-23T09:00:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-005/basico",
    },
    {
      id: "DLV-EJ-005-1",
      name: "Proyecto de ejecución (ejemplo)",
      phase: 5,
      status: "approved",
      version: 2,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: null,
      issued_at: null,
      folder_link: "https://ejemplo.example/proyectos/pry-ej-005/ejecucion",
    },
    {
      id: "DLV-EJ-005-2",
      name: "Estructura (ejemplo)",
      phase: 5,
      status: "issued",
      version: 1,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-11-05T10:15:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-005/estructura",
    },
  ],
  // Phase 4: the issued documents the municipal procedure of RGB-37 links its corrections to.
  "PRY-EJ-006": [
    {
      id: "DLV-EJ-006-1",
      name: "Proyecto básico (ejemplo)",
      phase: 4,
      status: "issued",
      version: 1,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-11-25T10:00:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-006/basico",
    },
    {
      id: "DLV-EJ-006-2",
      name: "Estudio geotécnico (ejemplo)",
      phase: 4,
      status: "issued",
      version: 2,
      author: SAMPLE_USER,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "firmante-ejemplo",
      issued_at: "2026-11-10T10:00:00+00:00",
      folder_link: "https://ejemplo.example/proyectos/pry-ej-006/geotecnico",
    },
  ],
};

const TRANSITION_VERBS: Record<DeliverableAction, string> = {
  submit: "enviar a revisión",
  return_to_draft: "devolver a borrador",
  approve: "aprobar",
  issue: "emitir",
  correct: "subsanar",
  finalize: "pasar a final",
  archive: "archivar",
};

const PERMISSION_LABELS: Record<ActionPermission, string> = {
  edit: "el equipo que edita el proyecto",
  approve: "el líder técnico del proyecto",
  issue: "el firmante habilitado del proyecto",
};

const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

function granted(actor: SampleActor, action: DeliverableAction): boolean {
  const permission = ACTION_PERMISSION[action];
  return permission === "edit" ? actor.editor : permission === "approve" ? actor.approver : actor.issuer;
}

function permissionsFor(status: DocumentStatus, actor: SampleActor): DeliverablePermissions {
  return {
    can_edit: actor.editor && !LOCKED_STATUSES.has(status),
    actions: TRANSITIONS_BY_STATUS[status].filter((action) => granted(actor, action)),
  };
}

const sampleView = (document: SampleDocument, actor: SampleActor): Deliverable => ({
  ...copy(document),
  permissions: permissionsFor(document.status, actor),
});

const forbidden = (action: DeliverableAction) =>
  new ApiError(
    403,
    "forbidden",
    `No tienes permiso para esta acción sobre el entregable. Pueden hacerlo: ${PERMISSION_LABELS[ACTION_PERMISSION[action]]}.`,
  );

const sampleNameProblem = (draft: string): string | null => {
  const name = draft.trim();
  if (name === "") return "es obligatorio";
  if (UNSTORABLE.test(name)) return "contiene caracteres no permitidos";
  if (Array.from(name).length > NAME_LIMIT) return `admite como máximo ${NAME_LIMIT} caracteres`;
  return null;
};

const sampleLinkError = (): ApiError =>
  new ApiError(
    422,
    "invalid_link",
    "El campo «Enlace» no es válido: debe empezar por http:// o https:// e incluir el dominio.",
    "folder_link",
  );

/**
 * In-memory API for the fictitious `PRY-EJ-*` samples: same rules and answers as the server, never the network. Each
 * call gives a fresh state; the sample person is the project director of PRY-EJ-001 and a sole practitioner in
 * PRY-EJ-003 and PRY-EJ-005.
 */
export function createSampleDeliverablesApi(): DeliverablesApi {
  const documents = new Map<string, SampleDocument[]>(
    Object.entries(SAMPLE_DOCUMENTS).map(([code, list]) => [code, copy(list) as SampleDocument[]]),
  );
  let created = 0;

  const actorOf = (code: string): SampleActor => SAMPLE_ACTORS[code] ?? SAMPLE_READER;

  const documentsOf = (code: string): SampleDocument[] => {
    if (!SAMPLE_CODES.has(code)) throw new ApiError(404, "project_not_found", `No existe el proyecto ${code}.`);
    const list = documents.get(code);
    if (list) return list;
    documents.set(code, []);
    return documents.get(code)!;
  };

  const locate = (code: string, id: string): SampleDocument => {
    const document = documentsOf(code).find((candidate) => candidate.id === id);
    if (!document) throw new ApiError(404, "deliverable_not_found", "No existe el entregable indicado en este proyecto.");
    return document;
  };

  const replace = (code: string, updated: SampleDocument): SampleDocument => {
    const list = documentsOf(code);
    const index = list.findIndex((candidate) => candidate.id === updated.id);
    list[index] = updated;
    return updated;
  };

  return {
    list: async (code) => {
      const actor = actorOf(code);
      return documentsOf(code).map((document) => sampleView(document, actor));
    },
    create: async (code, input) => {
      const list = documentsOf(code);
      const actor = actorOf(code);
      if (!actor.editor) throw forbidden("submit");
      const nameProblem = sampleNameProblem(input.name);
      if (nameProblem) throw new ApiError(422, "invalid_field", `El campo «Nombre» no es válido: ${nameProblem}.`, "name");
      if (!isWebLink(input.folder_link.trim())) throw sampleLinkError();
      const document: SampleDocument = {
        id: `DLV-EJ-NEW-${++created}`,
        name: input.name.trim(),
        phase: SAMPLE_PHASES[code] ?? 0,
        status: "draft",
        version: 1,
        author: SAMPLE_USER,
        reviewer: null,
        approver: null,
        signatory: null,
        issued_at: null,
        folder_link: input.folder_link.trim(),
      };
      list.push(document);
      return sampleView(document, actor);
    },
    edit: async (code, id, changes) => {
      const actor = actorOf(code);
      if (!actor.editor) throw forbidden("submit");
      const document = locate(code, id);
      if (LOCKED_STATUSES.has(document.status)) {
        throw new ApiError(
          409,
          "deliverable_locked",
          "El entregable está emitido o cerrado: no se puede modificar. Para corregirlo, abre una versión nueva subsanándolo.",
        );
      }
      const keys = Object.keys(changes);
      if (keys.length === 0 || keys.some((key) => key !== "name" && key !== "folder_link")) {
        throw new ApiError(422, "invalid_field", "El campo «Cambios» no es válido: no hay cambios que guardar.", "fields");
      }
      const updated: SampleDocument = { ...document };
      if (changes.name !== undefined) {
        const nameProblem = sampleNameProblem(changes.name);
        if (nameProblem) throw new ApiError(422, "invalid_field", `El campo «Nombre» no es válido: ${nameProblem}.`, "name");
        updated.name = changes.name.trim();
      }
      if (changes.folder_link !== undefined) {
        if (!isWebLink(changes.folder_link.trim())) throw sampleLinkError();
        updated.folder_link = changes.folder_link.trim();
      }
      return sampleView(replace(code, updated), actor);
    },
    transition: async (code, id, action) => {
      const actor = actorOf(code);
      const document = locate(code, id);
      if (!TRANSITIONS_BY_STATUS[document.status].includes(action)) {
        throw new ApiError(
          409,
          "invalid_transition",
          `No se puede ${TRANSITION_VERBS[action] ?? action} un entregable en estado «${STATUS_LABELS[document.status]}»: esa transición no está permitida.`,
        );
      }
      if (!granted(actor, action)) throw forbidden(action);
      const updated: SampleDocument = { ...document };
      switch (action) {
        case "submit":
          updated.status = "in_review";
          break;
        case "return_to_draft":
          updated.status = "draft";
          updated.reviewer = null;
          updated.approver = null;
          break;
        case "approve":
          updated.status = "approved";
          updated.reviewer = SAMPLE_USER;
          updated.approver = SAMPLE_USER;
          break;
        case "issue":
          updated.status = "issued";
          updated.signatory = SAMPLE_USER;
          updated.issued_at = new Date().toISOString();
          break;
        case "correct":
          updated.status = "corrected";
          updated.version = document.version + 1;
          updated.reviewer = null;
          updated.approver = null;
          updated.signatory = null;
          updated.issued_at = null;
          break;
        case "finalize":
          updated.status = "final";
          break;
        case "archive":
          updated.status = "archived";
          break;
      }
      return sampleView(replace(code, updated), actor);
    },
  };
}

/** The simulated API for a `PRY-EJ-*` sample, the HTTP one otherwise. */
export function deliverablesApiFor(code: string): DeliverablesApi {
  return isSampleProject(code) ? createSampleDeliverablesApi() : createDeliverablesApi();
}
