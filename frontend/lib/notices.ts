/**
 * RGB-21 «Avisos»: overdue pauses the caller can resume, read from `GET /api/notices`
 * (docs/plans/RGB-21/contract-overdue-notice.md). `fetchNotices` validates the shape, maps snake_case
 * to the front model (reasons in the `client-wait` vocabulary of `lib/timing.ts`) and keeps the
 * contract's order: most overdue first, then project code. Only the `pause_overdue` kind is known; other
 * kinds are skipped (and not counted) until the front learns to show them.
 */
import { ApiError, request as defaultRequest, type ApiRequest } from "@/lib/api";
import { reasonFromApi } from "@/lib/pauses";
import type { PhaseId } from "@/lib/phases";
import type { PauseReason } from "@/lib/timing";

export const PAUSE_OVERDUE = "pause_overdue";

export interface Notice {
  kind: typeof PAUSE_OVERDUE;
  projectCode: string;
  projectName: string;
  phase: PhaseId;
  reason: PauseReason;
  /** ISO yyyy-mm-dd; shown with `formatDate` of `lib/timing.ts`. */
  expectedResumption: string;
  daysOverdue: number;
}

export interface Notices {
  notices: Notice[];
  count: number;
}

/** «1 día», «9 días». */
export function delayText(days: number): string {
  return `${days} ${days === 1 ? "día" : "días"}`;
}

/** Most overdue first; the project code breaks ties. Returns a new array. */
export function sortNotices(notices: readonly Notice[]): Notice[] {
  return [...notices].sort(
    (a, b) => b.daysOverdue - a.daysOverdue || (a.projectCode < b.projectCode ? -1 : a.projectCode > b.projectCode ? 1 : 0),
  );
}

const INVALID_RESPONSE = "La respuesta del servidor no es válida. Inténtalo de nuevo.";
const invalidResponse = () => new ApiError(502, "invalid_notices_response", INVALID_RESPONSE);
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function toNotice(value: Record<string, unknown>): Notice {
  const { project_code, project_name, phase, reason, expected_resumption, days_overdue } = value;
  if (
    typeof project_code !== "string" ||
    typeof project_name !== "string" ||
    typeof phase !== "number" ||
    typeof reason !== "string" ||
    typeof expected_resumption !== "string" ||
    !ISO_DATE.test(expected_resumption) ||
    typeof days_overdue !== "number"
  ) {
    throw invalidResponse();
  }
  return {
    kind: PAUSE_OVERDUE,
    projectCode: project_code,
    projectName: project_name,
    phase: phase as PhaseId,
    reason: reasonFromApi(reason),
    expectedResumption: expected_resumption,
    daysOverdue: days_overdue,
  };
}

export async function fetchNotices(request: ApiRequest = defaultRequest): Promise<Notices> {
  const body = await request<unknown>("/api/notices");
  if (!isRecord(body) || !Array.isArray(body.notices)) throw invalidResponse();
  const known = body.notices.filter((item) => {
    if (!isRecord(item)) throw invalidResponse();
    return item.kind === PAUSE_OVERDUE;
  });
  const notices = sortNotices(known.map((item) => toNotice(item as Record<string, unknown>)));
  return { notices, count: notices.length };
}
