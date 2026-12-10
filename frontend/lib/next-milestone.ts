/**
 * RGB-11 (slice B): the next milestone of a project, name and due date, as project data.
 * `GET /api/projects/{code}/next-milestone` → `{ name, due_on, can_edit }`;
 * `PUT` with `{ name, due_on }` saves it (403 without authority, 422 with `field`).
 * A past date is allowed: the milestone is just overdue.
 */
import { request as defaultRequest, type ApiRequest } from "@/lib/api";

export interface NextMilestone {
  name: string | null;
  /** ISO date yyyy-mm-dd, or `null` when the project has no dated milestone. */
  dueOn: string | null;
  /** Decided by the server: partner, director or the project's own director. */
  canEdit: boolean;
}

export type MilestoneField = "name" | "dueOn";
export const MILESTONE_FIELDS: readonly MilestoneField[] = ["name", "dueOn"];
export type MilestoneDraft = Record<MilestoneField, string>;
export type MilestoneErrors = Partial<Record<MilestoneField, string>>;

export const MILESTONE_NAME_MAX = 200;

export const MILESTONE_FIELD_LABELS: Record<MilestoneField, string> = { name: "Nombre", dueOn: "Fecha" };

/** Maps the `field` of an API error onto the form field. */
export const MILESTONE_FIELD_FROM_API: Readonly<Record<string, MilestoneField>> = { name: "name", due_on: "dueOn" };

interface ApiMilestone {
  name: string | null;
  due_on: string | null;
  can_edit: boolean;
}

const path = (code: string) => `/api/projects/${encodeURIComponent(code)}/next-milestone`;
const fromApi = (m: ApiMilestone): NextMilestone => ({ name: m.name, dueOn: m.due_on, canEdit: m.can_edit });

export async function fetchNextMilestone(code: string, request: ApiRequest = defaultRequest): Promise<NextMilestone> {
  return fromApi(await request<ApiMilestone>(path(code)));
}

export async function saveNextMilestone(
  code: string,
  draft: { name: string; dueOn: string },
  request: ApiRequest = defaultRequest,
): Promise<NextMilestone> {
  return fromApi(await request<ApiMilestone>(path(code), { method: "PUT", body: { name: draft.name, due_on: draft.dueOn } }));
}

const required = (field: MilestoneField) => `El campo «${MILESTONE_FIELD_LABELS[field]}» es obligatorio.`;
const invalid = (field: MilestoneField, reason: string) => `El campo «${MILESTONE_FIELD_LABELS[field]}» no es válido: ${reason}.`;

/** Same rules and messages as the API, so the text does not change with its origin. */
export function validateNextMilestone(draft: MilestoneDraft): MilestoneErrors {
  const errors: MilestoneErrors = {};
  const name = draft.name.trim();
  if (!name) errors.name = required("name");
  else if (name.length > MILESTONE_NAME_MAX) errors.name = invalid("name", `admite como máximo ${MILESTONE_NAME_MAX} caracteres`);

  const date = draft.dueOn.trim();
  if (!date) errors.dueOn = required("dueOn");
  else if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) errors.dueOn = invalid("dueOn", "debe ser una fecha con formato aaaa-mm-dd");
  else if (!isRealDate(date)) errors.dueOn = invalid("dueOn", "no es una fecha existente");
  return errors;
}

function isRealDate(iso: string): boolean {
  const [year, month, day] = iso.split("-").map(Number);
  const parsed = new Date(Date.UTC(year, month - 1, day));
  return parsed.getUTCFullYear() === year && parsed.getUTCMonth() === month - 1 && parsed.getUTCDate() === day;
}

const MS_PER_DAY = 86_400_000;

/** Whole days a milestone is past due at `today` (both ISO dates); 0 without a date or when not yet overdue. */
export function milestoneDaysOverdue(dueOn: string | null, today: string): number {
  if (!dueOn) return 0;
  const days = Math.round((Date.parse(today) - Date.parse(dueOn)) / MS_PER_DAY);
  return days > 0 ? days : 0;
}

/** «Vencido hace N día(s)»: text, so the state does not depend on colour alone. */
export function milestoneOverdueText(days: number): string {
  return `Vencido hace ${days} ${days === 1 ? "día" : "días"}`;
}

/** The local calendar date as yyyy-mm-dd (the browser's «today», not UTC). */
export function todayIsoDate(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
