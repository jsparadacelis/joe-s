/**
 * RGB-38 · API JSON of a change request, as `/api/projects/{code}/change-requests` returns it.
 * Fictitious data only (ejemplo.example links, invented texts, made-up UUIDs). Use `changeRequest({...})` to derive more.
 *
 * Expects from `@/lib/change-requests` the types ChangeRequest, ChangeStatus, ChangeAction, ChangeRequestPermissions,
 * Impact and DeliverableOption.
 */
import type {
  ChangeAction,
  ChangeRequest,
  ChangeRequestPermissions,
  ChangeStatus,
  DeliverableOption,
  Impact,
} from "@/lib/change-requests";

/** Deliverables of the project, as `GET /api/projects/{code}/deliverables` would name them (UUIDs, like the server). */
export const DELIVERABLE_PLANS: DeliverableOption = { id: "d0000000-0000-4000-8000-000000000001", name: "Planos de planta (ejemplo)" };
export const DELIVERABLE_REPORT: DeliverableOption = { id: "d0000000-0000-4000-8000-000000000002", name: "Memoria descriptiva (ejemplo)" };
export const DELIVERABLES: DeliverableOption[] = [DELIVERABLE_PLANS, DELIVERABLE_REPORT];

export const NO_IMPACT: Impact = {
  scope: { applies: false, description: "" },
  design: { applies: false, description: "" },
  regulation: { applies: false, description: "" },
  schedule: { applies: false, description: "" },
  documentation: { applies: false, description: "" },
};

/** What somebody of the editing team (not the project director) may do in each state. */
const EDITOR_ACTIONS: Record<ChangeStatus, ChangeAction[]> = {
  proposed: ["analyze"],
  analyzed: [],
  approved: ["implement"],
  rejected: [],
  implemented: [],
};

const LOCKED: ChangeStatus[] = ["approved", "rejected", "implemented"];

/** A change request with the permissions of somebody who edits the project but does not record decisions. */
export function changeRequest(overrides: Partial<ChangeRequest> = {}): ChangeRequest {
  const status = overrides.status ?? "proposed";
  const decided = LOCKED.includes(status);
  const permissions: ChangeRequestPermissions = {
    can_edit: !decided,
    actions: EDITOR_ACTIONS[status],
    ...overrides.permissions,
  };
  return {
    id: "c0000000-0000-4000-8000-000000000001",
    origin: "Petición del promotor (ejemplo)",
    cause: "El promotor quiere un dormitorio más (ejemplo).",
    description: "Ampliar la planta primera (ejemplo)",
    impact: {
      ...NO_IMPACT,
      scope: { applies: true, description: "Un dormitorio más en planta primera (ejemplo)." },
      schedule: { applies: true, description: "Dos semanas más de proyecto (ejemplo)." },
    },
    options: ["Ampliar hacia el patio (ejemplo)", "Aprovechar el bajo cubierta (ejemplo)"],
    recommendation: "Ampliar hacia el patio (ejemplo).",
    decision: "",
    affected_documents: [DELIVERABLE_PLANS.id, "https://ejemplo.example/carpeta/cambio"],
    status,
    version: 1,
    decision_date: decided ? "2026-12-10" : null,
    decision_medium: decided ? "meeting" : null,
    decided_by: decided ? "director-ejemplo" : null,
    ...overrides,
    permissions,
  };
}

export const API_CHANGE_PROPOSED = changeRequest();

export const API_CHANGE_ANALYZED = changeRequest({
  id: "c0000000-0000-4000-8000-000000000002",
  description: "Cambiar la carpintería exterior (ejemplo)",
  origin: "Revisión técnica (ejemplo)",
  status: "analyzed",
  version: 2,
});

export const API_CHANGE_APPROVED = changeRequest({
  id: "c0000000-0000-4000-8000-000000000003",
  description: "Sustituir la cubierta plana por inclinada (ejemplo)",
  status: "approved",
  version: 3,
  decision: "Se aprueba la cubierta inclinada (ejemplo).",
});

export const API_CHANGE_REJECTED = changeRequest({
  id: "c0000000-0000-4000-8000-000000000004",
  description: "Añadir un sótano (ejemplo)",
  status: "rejected",
  version: 3,
  decision_date: "2026-11-20",
  decision_medium: "email",
  decision: "El promotor no asume el sobrecoste (ejemplo).",
});

export const API_CHANGE_IMPLEMENTED = changeRequest({
  id: "c0000000-0000-4000-8000-000000000005",
  description: "Mover la escalera (ejemplo)",
  status: "implemented",
  version: 4,
});
