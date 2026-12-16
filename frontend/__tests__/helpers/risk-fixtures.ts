/**
 * RGB-39 · API JSON of risks, issues and decisions, as `/api/projects/{code}/risks` and `/decisions` return them
 * (`backend/app/api/risk_routes.py`, `decision_routes.py`). Fictitious data only (ejemplo.example emails, invented
 * texts). Use `risk({...})` and `decision({...})` to derive more.
 *
 * Expects from `@/lib/risks` the types `Risk`, `RiskAction`, `RiskPermissions` and `Decision`.
 */
import type { Alert } from "@/lib/alerts-api";
import type { Member } from "@/lib/members";
import type { Decision, Risk, RiskAction, RiskPermissions } from "@/lib/risks";

/** The server's valid transitions by kind and status (`_TRANSITIONS` in `risks/domain/risk.py`). */
function validActionsOf(kind: Risk["kind"], status: Risk["status"]): RiskAction[] {
  if (status === "proposed") return ["accept", "dismiss"];
  if (status === "open") return kind === "risk" ? ["close", "occur"] : ["close"];
  return [];
}

/** A risk with the permissions of somebody who edits the project. */
export function risk(overrides: Partial<Risk> = {}): Risk {
  const kind = overrides.kind ?? "risk";
  const status = overrides.status ?? "open";
  const permissions: RiskPermissions = {
    can_edit: status === "proposed" || status === "open",
    actions: validActionsOf(kind, status),
    ...overrides.permissions,
  };
  return {
    id: "RSK-EJ-001",
    kind,
    status,
    description: "Retraso en la licencia de obra (ejemplo)",
    impact: "high",
    owner_id: "MEM-EJ-001",
    response: "Adelantar la documentación al ayuntamiento (ejemplo).",
    review_on: "2027-01-15",
    origin_alert: null,
    dismissal_reason: null,
    from_risk_id: null,
    issue_id: null,
    version: 1,
    ...overrides,
    permissions,
  };
}

export const MEMBERS: Member[] = [
  { id: "MEM-EJ-001", email: "arquitecta@ejemplo.example", role: "architect", qualifications: [], status: "active" },
  { id: "MEM-EJ-002", email: "tecnico@ejemplo.example", role: "technical_lead", qualifications: [], status: "invited" },
  { id: "MEM-EJ-003", email: "antigua@ejemplo.example", role: "architect", qualifications: [], status: "revoked" },
];

export const API_RISK_OPEN = risk();

export const API_RISK_PROPOSED = risk({
  id: "RSK-EJ-002",
  status: "proposed",
  description: "La pendiente de la parcela no encaja con el tipo de vivienda (ejemplo).",
  impact: "medium",
  owner_id: null,
  response: "Revisar la topografía con el cliente (ejemplo).",
  review_on: null,
  origin_alert: "slope_vs_type",
});

export const API_ISSUE_OPEN = risk({
  id: "RSK-EJ-003",
  kind: "issue",
  description: "Filtración en el sótano (ejemplo)",
  impact: "medium",
  owner_id: "MEM-EJ-002",
  review_on: "2026-12-20",
});

export const API_RISK_DISMISSED = risk({
  id: "RSK-EJ-004",
  status: "dismissed",
  description: "Subida del precio del acero (ejemplo)",
  impact: "low",
  owner_id: null,
  response: null,
  review_on: null,
  origin_alert: "price_alert",
  dismissal_reason: "Ya está cubierto por el contrato (ejemplo).",
  version: 2,
});

/** A risk that happened: closed, linked to the issue RSK-EJ-006. */
export const API_RISK_OCCURRED = risk({
  id: "RSK-EJ-005",
  status: "closed",
  description: "Lluvias durante la excavación (ejemplo)",
  issue_id: "RSK-EJ-006",
  version: 3,
});

export const API_ISSUE_FROM_RISK = risk({
  id: "RSK-EJ-006",
  kind: "issue",
  description: "Lluvias durante la excavación (ejemplo)",
  from_risk_id: "RSK-EJ-005",
});

export const ALERTS: Alert[] = [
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
    suggestion: "Consultar el mapa de riesgos (ejemplo).",
    fields: ["flood"],
  },
];

/** A decision anybody who edits the project can supersede. */
export function decision(overrides: Partial<Decision> = {}): Decision {
  const supersededBy = overrides.superseded_by ?? null;
  return {
    id: "DEC-EJ-001",
    summary: "Fachada de ladrillo visto (ejemplo)",
    decided_by: "Cliente (ejemplo)",
    decided_on: "2026-11-02",
    recorded_by: "usuario-ejemplo",
    supersedes: null,
    superseded_by: null,
    ...overrides,
    permissions: { can_supersede: supersededBy === null, ...overrides.permissions },
  };
}

/** A chain: DEC-EJ-001 superseded by DEC-EJ-002, superseded by DEC-EJ-003 (in force). */
export const API_DECISION_FIRST = decision({ superseded_by: "DEC-EJ-002" });
export const API_DECISION_SECOND = decision({
  id: "DEC-EJ-002",
  summary: "Fachada de piedra (ejemplo)",
  decided_on: "2026-11-20",
  supersedes: "DEC-EJ-001",
  superseded_by: "DEC-EJ-003",
});
export const API_DECISION_THIRD = decision({
  id: "DEC-EJ-003",
  summary: "Fachada de piedra con zócalo de hormigón (ejemplo)",
  decided_by: "Dirección del estudio (ejemplo)",
  decided_on: "2026-12-01",
  supersedes: "DEC-EJ-002",
});
export const API_DECISION_ALONE = decision({
  id: "DEC-EJ-004",
  summary: "Carpintería exterior de madera (ejemplo)",
  decided_on: "2026-10-10",
});
