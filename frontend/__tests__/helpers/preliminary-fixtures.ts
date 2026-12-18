/* eslint-disable @typescript-eslint/no-explicit-any */
/**
 * RGB-35 · API JSON of a preliminary package, as `GET /api/projects/{code}/preliminary-package` returns it.
 * Fictitious data only (example.test links, invented alternatives). Use `preliminary({...})` to derive more.
 */
type Json = Record<string, unknown>;

export const FIELDS_FILLED = {
  alternatives: ["Rehabilitación integral", "Ampliación en dos plantas"],
  target_cost: 250000,
  materiality_links: ["https://ejemplo.example/carpeta-anteproyecto"],
  client_approval: { date: "2026-12-01", registered_by: "demo-user" },
};

const COMPLETE = {
  missing: [],
  alternatives_studied: true,
  target_cost_set: true,
  materiality_links_added: true,
  client_approval_recorded: true,
  complete: true,
};

/** Builds a package; `fields`, `completeness` and `permissions` are merged over the complete editable one. */
export function preliminary(overrides: { fields?: Json; completeness?: Json; permissions?: Json } & Json = {}): any {
  const { fields, completeness, permissions, ...rest } = overrides;
  return {
    code: "PRY-2026-001",
    phase: 3,
    frozen_version: null,
    ...rest,
    fields: { ...FIELDS_FILLED, ...fields },
    completeness: { ...COMPLETE, ...completeness },
    permissions: { can_edit: true, can_promote: true, ...permissions },
  };
}

/** Phase 3, the project director, ready to promote. */
export const API_PACKAGE_COMPLETE = preliminary();

/** Phase 3, the project director, nothing filled in yet. */
export const API_PACKAGE_EMPTY = preliminary({
  fields: { alternatives: [], target_cost: null, materiality_links: [], client_approval: null },
  completeness: {
    missing: ["Alternativas estudiadas", "Coste objetivo", "Materialidad e imágenes", "Aprobación del cliente"],
    alternatives_studied: false,
    target_cost_set: false,
    materiality_links_added: false,
    client_approval_recorded: false,
    complete: false,
  },
  permissions: { can_promote: false },
});

/** Phase 3, the project director: cost and approval missing. */
export const API_PACKAGE_INCOMPLETE = preliminary({
  fields: { target_cost: null, client_approval: null },
  completeness: {
    missing: ["Coste objetivo", "Aprobación del cliente"],
    target_cost_set: false,
    client_approval_recorded: false,
    complete: false,
  },
  permissions: { can_promote: false },
});

/** Phase 3, an architect of the project: can save, cannot promote (complete package). */
export const API_PACKAGE_EDITOR_ONLY = preliminary({ permissions: { can_edit: true, can_promote: false } });

/** Phase 3, administration: only reads. */
export const API_PACKAGE_READ_ONLY = preliminary({ permissions: { can_edit: false, can_promote: false } });

/** Phase 4: the frozen version 1, read-only. */
export const API_PACKAGE_FROZEN = preliminary({ phase: 4, frozen_version: 1, permissions: { can_edit: false, can_promote: false } });

/** POST .../promote 200. */
export const API_PROMOTE_PACKAGE_RESULT = {
  code: "PRY-2026-001",
  action: "promote",
  previous_phase: 3,
  current_phase: 4,
  frozen_version: 1,
  package: API_PACKAGE_FROZEN,
};
