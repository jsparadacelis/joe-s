/**
 * Portfolio (RGB-11) read from the API (RGB-13): `fetchPortfolio` calls `GET /api/portfolio` and maps
 * snake_case to the row contract below; the pure functions stay in the front end as presentation logic.
 * The former sample rows live on only as test fixtures (`__tests__/helpers/portfolio-sample.ts`).
 */
import { request as defaultRequest, type ApiRequest } from "@/lib/api";
import type { PhaseId } from "@/lib/phases";
import { pauseSummaryFromApi, type ApiPauseSummary, type PauseSummary } from "@/lib/pauses";
import {
  REASON_LABEL,
  TRAFFIC_LIGHT_LABEL,
  consumptionPercent,
  type TrafficLight,
} from "@/lib/timing";

/** `unknown` («Sin calcular»): the API has no traffic light for a project that is neither phase 0 nor paused. */
export type PortfolioStatus = "green" | "amber" | "red" | "paused" | "no-plan" | "unknown";

export interface PortfolioRow {
  code: string;
  name: string;
  phase: PhaseId;
  /** `no-plan` if and only if the project is an opportunity (phase 0). */
  status: PortfolioStatus;
  /** `date` is an ISO date (yyyy-mm-dd), or `null` when the milestone has no date yet. */
  nextMilestone: { name: string; date: string | null } | null;
  /** Stable id of the owner (`owner_id`); `null` without owner. The filter compares by it, not by name. */
  ownerId: string | null;
  owner: string;
  blocker: string | null;
  /** Calendar days since the sheet was edited; `null` when the API has no recorded sheet date. */
  daysSinceUpdate: number | null;
  /**
   * RGB-8: the project meets the activation criteria (started phase, responsible, next milestone
   * and traffic light). It is the rule behind «Proyectos activos», not `status !== "no-plan"`.
   */
  active: boolean;
  /**
   * Active and planned weeks of the CURRENT phase (same as `PhaseTiming` in lib/timing.ts).
   * `null` when the API has no plan weeks: always for `no-plan`, and for any other status until the
   * plan is calculated (RGB-16/21). Paused rows keep their frozen weeks when there are any.
   */
  phaseWeeks: { active: number; planned: number } | null;
  /**
   * RGB-21: the open pause (reason, expected resumption, overdue). Can be `null` while `status` is `paused`
   * (an open pause that only exists in `projects.paused`); never set for other statuses.
   */
  pause: PauseSummary | null;
  /**
   * RGB-11: the stored traffic light of a started project, kept while it is paused (`status` then says
   * `paused`); `null` for an opportunity or without a light. It is what «En riesgo» counts.
   */
  trafficLight: TrafficLight | null;
}

/** What the view needs: the rows and the reference date (`as_of`, UTC) of the API. */
export interface Portfolio {
  asOf: string;
  rows: PortfolioRow[];
}

export interface PortfolioSummary {
  active: number;
  atRisk: number;
  milestonesIn7Days: number;
  staleSheets: number;
}

export const STALE_AFTER_DAYS = 7;
const MILESTONE_WINDOW_DAYS = 7;
const MS_PER_DAY = 86_400_000;

/** Sentinel for «everything» in the filters. */
export const ALL_FILTER = "all";

/** Sentinel for «rows without owner» in the owner filter; it cannot collide with an id or `ALL_FILTER`. */
export const NO_OWNER_FILTER = "__no-owner__";

export type OwnerOption = { id: string; label: string };

export interface PortfolioFilter {
  status: PortfolioStatus | typeof ALL_FILTER;
  /** Owner id, `NO_OWNER_FILTER` or `ALL_FILTER`. */
  owner: string;
}

export const STATUS_LABEL: Record<PortfolioStatus, string> = {
  ...TRAFFIC_LIGHT_LABEL,
  paused: "En pausa",
  "no-plan": "Sin plan",
  unknown: "Sin calcular",
};

export function isStale(row: PortfolioRow): boolean {
  return row.daysSinceUpdate !== null && row.daysSinceUpdate > STALE_AFTER_DAYS;
}

/** Days from `from` to `to` (ISO dates), computed in UTC so time zones and DST do not matter. */
function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / MS_PER_DAY);
}

export function summarizePortfolio(rows: readonly PortfolioRow[], today: string): PortfolioSummary {
  const dueSoon = (row: PortfolioRow) => {
    if (!row.nextMilestone?.date) return false;
    const days = daysBetween(today, row.nextMilestone.date);
    return days >= 0 && days <= MILESTONE_WINDOW_DAYS;
  };
  return {
    active: rows.filter((row) => row.active).length,
    // RGB-11: by the light, so a paused project with an amber or red light is still at risk.
    atRisk: rows.filter((row) => row.trafficLight === "amber" || row.trafficLight === "red").length,
    milestonesIn7Days: rows.filter(dueSoon).length,
    staleSheets: rows.filter(isStale).length,
  };
}

/**
 * Consumption of the current phase; `null` without weeks or without a light. Independent of `status`;
 * percent is not capped. The colour is the traffic light the server calculated (RGB-11 slice C): the
 * front never decides it again for real projects.
 */
export function phaseWeeksProgress(
  row: Pick<PortfolioRow, "phaseWeeks" | "trafficLight">,
): { percent: number; trafficLight: TrafficLight } | null {
  if (!row.phaseWeeks || !row.trafficLight) return null;
  const { active, planned } = row.phaseWeeks;
  return { percent: consumptionPercent(active, planned), trafficLight: row.trafficLight };
}

export function filterPortfolio(rows: readonly PortfolioRow[], filter: PortfolioFilter): PortfolioRow[] {
  return rows.filter(
    (row) =>
      (filter.status === ALL_FILTER || row.status === filter.status) &&
      (filter.owner === ALL_FILTER || (row.ownerId ?? NO_OWNER_FILTER) === filter.owner),
  );
}

/** One option per distinct owner id, sorted by label; a repeated label gets « (n)», «Sin responsable» only if needed. */
export function ownerOptions(rows: readonly PortfolioRow[]): OwnerOption[] {
  const labels = new Map<string, string>();
  let withoutOwner = false;
  for (const row of rows) {
    if (row.ownerId === null) withoutOwner = true;
    else if (!labels.has(row.ownerId)) labels.set(row.ownerId, row.owner);
  }
  const sorted = [...labels].sort(([idA, a], [idB, b]) => a.localeCompare(b, "es") || idA.localeCompare(idB));
  const seen = new Map<string, number>();
  const options = sorted.map(([id, label]) => {
    const n = (seen.get(label) ?? 0) + 1;
    seen.set(label, n);
    return { id, label: n === 1 ? label : `${label} (${n})` };
  });
  return withoutOwner ? [...options, { id: NO_OWNER_FILTER, label: NO_OWNER_LABEL }] : options;
}

// ---- API (GET /api/portfolio) ----

interface ApiPortfolioProject {
  code: string;
  name: string;
  phase: PhaseId;
  status: string;
  next_milestone: { name: string; date: string | null } | null;
  owner_id: string | null;
  owner_name: string | null;
  blocker: string | null;
  days_since_update: number | null;
  phase_weeks: { active: number; planned: number } | null;
  /** RGB-8: whether the project meets the activation criteria. Absent in an older back. */
  active?: boolean;
  /** Additive field of RGB-21; absent in an older back. */
  pause?: ApiPauseSummary | null;
  /** RGB-11: the stored light, kept while paused. Absent in an older back. */
  traffic_light?: string | null;
}

interface ApiPortfolio {
  as_of: string;
  projects: ApiPortfolioProject[];
}

export const NO_OWNER_LABEL = "Sin responsable";

const API_STATUS: Record<string, PortfolioStatus> = {
  no_plan: "no-plan",
  paused: "paused",
  green: "green",
  amber: "amber",
  red: "red",
  unknown: "unknown",
};

const isTrafficLight = (value: string | null | undefined): value is TrafficLight =>
  value === "green" || value === "amber" || value === "red";

/** The API light; an older back without the field gives the light of the status (none while paused). */
function trafficLightOf(project: ApiPortfolioProject): TrafficLight | null {
  if (project.traffic_light === undefined) return isTrafficLight(project.status) ? project.status : null;
  return isTrafficLight(project.traffic_light) ? project.traffic_light : null;
}

const firstText = (...values: (string | null | undefined)[]) => values.find((v) => v != null && v.trim() !== "");

function toRow(project: ApiPortfolioProject): PortfolioRow {
  const pause = project.pause ? pauseSummaryFromApi(project.pause) : null;
  return {
    code: project.code,
    name: project.name,
    phase: project.phase,
    // A status this client does not know is shown as «Sin calcular» rather than breaking the table.
    status: API_STATUS[project.status] ?? "unknown",
    nextMilestone: project.next_milestone && { name: project.next_milestone.name, date: project.next_milestone.date },
    ownerId: project.owner_id,
    owner: firstText(project.owner_name, project.owner_id) ?? NO_OWNER_LABEL,
    // RGB-11: «Bloqueo» is the reason of the open pause, with the labels of «Plan y tiempos»; an explicit
    // blocker of the API (none yet) would win.
    blocker: project.blocker ?? (pause && REASON_LABEL[pause.reason]),
    daysSinceUpdate: project.days_since_update,
    // Older back: the field is missing, so keep the previous behaviour (every row counted) until
    // the API is deployed. Once deployed, `false` must be respected.
    active: project.active ?? true,
    phaseWeeks: project.phase_weeks && { active: project.phase_weeks.active, planned: project.phase_weeks.planned },
    pause,
    trafficLight: trafficLightOf(project),
  };
}

export async function fetchPortfolio(request: ApiRequest = defaultRequest): Promise<Portfolio> {
  const { as_of, projects } = await request<ApiPortfolio>("/api/portfolio");
  return { asOf: as_of, rows: projects.map(toRow) };
}
