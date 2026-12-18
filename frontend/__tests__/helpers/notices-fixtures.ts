/**
 * Fictitious `GET /api/notices` payloads (docs/plans/RGB-21/contract-overdue-notice.md).
 * `API_NOTICES` is deliberately NOT in the contract's order, so the front's sorting is exercised.
 */
export const API_NOTICES = {
  notices: [
    {
      kind: "pause_overdue",
      project_code: "PRY-2026-007",
      project_name: "Nave ficticia del polígono (demo)",
      phase: 4,
      reason: "authority_wait",
      expected_resumption: "2026-12-09",
      days_overdue: 1,
    },
    {
      kind: "pause_overdue",
      project_code: "PRY-2026-005",
      project_name: "Local ficticio de la plaza (demo)",
      phase: 2,
      reason: "internal_decision",
      expected_resumption: "2026-12-01",
      days_overdue: 9,
    },
    {
      kind: "pause_overdue",
      project_code: "PRY-2026-003",
      project_name: "Vivienda ficticia (demo)",
      phase: 3,
      reason: "client_wait",
      expected_resumption: "2026-12-01",
      days_overdue: 9,
    },
    {
      kind: "pause_overdue",
      project_code: "PRY-2026-009",
      project_name: "Reforma ficticia del ático (demo)",
      phase: 5,
      reason: "other",
      expected_resumption: "2026-11-10",
      days_overdue: 30,
    },
  ],
  count: 4,
};

export const API_NO_NOTICES = { notices: [], count: 0 };

/** Codes in the contract's order: days_overdue descending, then project_code ascending. */
export const SORTED_CODES = ["PRY-2026-009", "PRY-2026-003", "PRY-2026-005", "PRY-2026-007"];

/** A `fetch` double that answers every request with `body` and `status`. */
export function mockFetch(body: unknown, status = 200) {
  return jest.fn().mockResolvedValue({ ok: status < 300, status, text: async () => JSON.stringify(body) });
}
