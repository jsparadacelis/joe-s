/**
 * RGB-37 · API JSON of the municipal procedure, as `GET /api/projects/{code}/municipal` and its writes return it
 * (`backend/app/api/municipal_routes.py`). Fictitious data only. Use `procedure({...})`, `requirement({...})` and
 * `deliverable({...})` to derive more.
 */
import type { Deliverable } from "@/lib/deliverables";
import type { MunicipalAction, MunicipalProcedure, MunicipalStatus, Requirement } from "@/lib/municipal";

/** The server's actions by status (`allowed_actions` in `municipal/domain/procedure.py`). */
function actionsOf(status: MunicipalStatus): MunicipalAction[] {
  if (status === "presented" || status === "corrected") return ["require", "grant"];
  if (status === "requirement") return ["correct", "toggle_task"];
  return [];
}

export function requirement(overrides: Partial<Requirement> = {}): Requirement {
  return {
    id: "REQ-EJ-001",
    description: "Falta justificar la accesibilidad del acceso principal (ejemplo)",
    received_on: "2026-12-10",
    due_on: "2027-01-09",
    status: "open",
    completed_on: null,
    issued_deliverable_id: "DLV-EJ-006-1",
    issued_version: 1,
    correction_deliverable_id: "DLV-EJ-006-1",
    correction_version: 2,
    tasks: [
      { id: "TSK-EJ-001", description: "Completar la memoria de accesibilidad (ejemplo)", done: true },
      { id: "TSK-EJ-002", description: "Corregir el plano de la planta baja (ejemplo)", done: false },
    ],
    ...overrides,
  };
}

/** A procedure with the permissions of somebody who edits the project. */
export function procedure(overrides: Partial<MunicipalProcedure> = {}): MunicipalProcedure {
  const status = overrides.status ?? "presented";
  return {
    id: "MUN-EJ-001",
    status,
    presented_on: "2026-12-01",
    granted_on: null,
    license_conditions: [],
    version: 1,
    requirements: [],
    // The server sends the authority wait's expected date only while presented or corrected.
    expected_answer: status === "presented" || status === "corrected" ? "2027-01-15" : null,
    permissions: { can_edit_project: true, actions: actionsOf(status), ...overrides.permissions },
    ...overrides,
  };
}

export const API_PRESENTED = procedure();

export const API_REQUIREMENT = procedure({ status: "requirement", version: 3, requirements: [requirement()] });

export const API_CORRECTED = procedure({
  status: "corrected",
  version: 5,
  requirements: [
    requirement({
      status: "corrected",
      completed_on: "2026-12-18",
      tasks: requirement().tasks.map((t) => ({ ...t, done: true })),
    }),
  ],
});

export const API_GRANTED = procedure({
  status: "granted",
  version: 6,
  granted_on: "2027-01-20",
  license_conditions: ["Inicio de las obras en un plazo de seis meses (ejemplo)", "Depósito de fianza de residuos (ejemplo)"],
  requirements: API_CORRECTED.requirements,
});

export const READ_ONLY = { can_edit_project: false, actions: [] as MunicipalAction[] };

export function deliverable(overrides: Partial<Deliverable> = {}): Deliverable {
  return {
    id: "DLV-EJ-006-1",
    name: "Proyecto básico (ejemplo)",
    phase: 4,
    status: "issued",
    version: 1,
    author: "usuario-ejemplo",
    reviewer: "lider-ejemplo",
    approver: "lider-ejemplo",
    signatory: "firmante-ejemplo",
    issued_at: "2026-11-25T10:00:00+00:00",
    folder_link: "https://ejemplo.example/proyectos/pry-ej-006/proyecto-basico",
    permissions: { can_edit: false, actions: [] },
    ...overrides,
  };
}

export const ISSUED_BASIC = deliverable();
export const ISSUED_GEOTECH = deliverable({
  id: "DLV-EJ-006-2",
  name: "Estudio geotécnico (ejemplo)",
  version: 2,
  issued_at: "2026-11-10T10:00:00+00:00",
});
export const DRAFT_DOC = deliverable({ id: "DLV-EJ-006-3", name: "Anexo de instalaciones (ejemplo)", status: "draft", issued_at: null, signatory: null });
