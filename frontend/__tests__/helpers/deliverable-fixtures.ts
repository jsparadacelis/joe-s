/**
 * RGB-36 · API JSON of a deliverable, as `/api/projects/{code}/deliverables` returns it.
 * Fictitious data only (ejemplo.example links, invented names). Use `deliverable({...})` to derive more.
 */
import type { Deliverable, DeliverableAction, DeliverablePermissions, DocumentStatus } from "@/lib/deliverables";

const ACTIONS_BY_STATUS: Record<DocumentStatus, DeliverableAction[]> = {
  draft: ["submit", "archive"],
  in_review: ["return_to_draft", "approve", "archive"],
  approved: ["issue", "archive"],
  issued: ["correct", "finalize"],
  corrected: ["submit"],
  final: ["archive"],
  archived: [],
};

/** A deliverable with the permissions of somebody who edits the project (no approval or issuance). */
export function deliverable(overrides: Partial<Deliverable> = {}): Deliverable {
  const status = overrides.status ?? "draft";
  const permissions: DeliverablePermissions = {
    can_edit: status === "draft" || status === "in_review" || status === "approved" || status === "corrected",
    actions: ACTIONS_BY_STATUS[status],
    ...overrides.permissions,
  };
  return {
    id: "DLV-EJ-001",
    name: "Memoria descriptiva (ejemplo)",
    phase: 3,
    status,
    version: 1,
    author: "usuario-ejemplo",
    reviewer: null,
    approver: null,
    signatory: null,
    issued_at: null,
    folder_link: "https://ejemplo.example/proyectos/carpeta",
    ...overrides,
    permissions,
  };
}

export const API_DELIVERABLE_DRAFT = deliverable();

export const API_DELIVERABLE_IN_REVIEW = deliverable({
  id: "DLV-EJ-002",
  name: "Planos de planta (ejemplo)",
  status: "in_review",
  permissions: { can_edit: true, actions: ["return_to_draft", "archive"] },
});

export const API_DELIVERABLE_APPROVED = deliverable({
  id: "DLV-EJ-003",
  name: "Estudio geotécnico (ejemplo)",
  status: "approved",
  reviewer: "lider-ejemplo",
  approver: "lider-ejemplo",
  permissions: { can_edit: true, actions: ["archive"] },
});

export const API_DELIVERABLE_ISSUED = deliverable({
  id: "DLV-EJ-004",
  name: "Memoria de obra (ejemplo)",
  status: "issued",
  version: 2,
  reviewer: "lider-ejemplo",
  approver: "lider-ejemplo",
  signatory: "firmante-ejemplo",
  issued_at: "2026-10-02T09:30:00+00:00",
  permissions: { can_edit: false, actions: ["correct", "finalize"] },
});
