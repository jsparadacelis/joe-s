/**
 * RGB-22 timing contract, SAMPLE (fictitious) data of the `PRY-EJ-*` projects and, since RGB-23 (B),
 * the client of `GET /api/projects/{code}/timing` for real projects.
 * The timing service (RGB-20/21) calculates active weeks, pause, totals,
 * calendar and deviation; the front end shows them as they are and only derives the
 * consumption percentage and the traffic light (presentation logic).
 */
import { request as defaultRequest, ApiError, type ApiRequest } from "@/lib/api";
import { reasonFromApi } from "@/lib/pauses";
import type { PhaseId } from "@/lib/phases";
import { isSampleProject } from "@/lib/projects";

export type PlannedPhase = Exclude<PhaseId, 0>;
export type PauseReason = "client-wait" | "authority-wait" | "internal-decision" | "other";

export const REASON_LABEL: Record<PauseReason, string> = {
  "client-wait": "Espera del cliente",
  "authority-wait": "Espera de organismo",
  "internal-decision": "Decisión interna",
  other: "Otra",
};

export interface PhaseTiming {
  phase: PlannedPhase;
  plannedWeeks: number;
  activeWeeks: number;
  pausedWeeks: number;
}

/** ISO dates yyyy-mm-dd. */
export interface Pause {
  from: string;
  to: string | null;
  phase: PlannedPhase;
  reason: PauseReason;
  weeks: number;
}

export interface ActivePause {
  from: string;
  reason: PauseReason;
  expectedResumption: string;
}

export interface TimingPlan {
  code: string;
  currentPhase: PlannedPhase;
  /** Always 7 entries, phases 1..7 in order. */
  phases: PhaseTiming[];
  /** History, from most recent to oldest. */
  pauses: Pause[];
  activePause: ActivePause | null;
  totalActiveWeeks: number;
  totalPlannedWeeks: number;
  totalPausedWeeks: number;
  calendarWeeks: number;
  /** Active against accumulated plan; positive = delay. */
  deviationWeeks: number;
}

export type TrafficLight = "green" | "amber" | "red";

export const TRAFFIC_LIGHT_LABEL: Record<TrafficLight, string> = {
  green: "En plazo",
  amber: "Atención",
  red: "Plan superado",
};

/** Weeks as shown in the Spanish UI: one decimal at most, decimal comma, no trailing «,0». */
export function formatWeeks(weeks: number): string {
  return weeks.toFixed(1).replace(/\.0$/, "").replace(".", ",");
}

/** Whole consumption percentage (no upper limit). Plan <= 0 returns 0. */
export function consumptionPercent(active: number, plan: number): number {
  if (plan <= 0) return 0;
  return Math.round((active / plan) * 100);
}

/**
 * Traffic light of the `PRY-EJ-*` samples only (the plan examples). Real projects get theirs from the
 * server (`backend/app/timing/domain/traffic_light.py`, RGB-11 slice C), which decides with exact days; the
 * two share cases (`backend/tests/timing/domain/traffic_light_cases.json`). Red if active > plan; amber
 * from 80 % (active/plan >= 4/5).
 */
export function consumptionTrafficLight(active: number, plan: number): TrafficLight {
  if (plan <= 0) return "green";
  if (active > plan) return "red";
  return active * 5 >= plan * 4 ? "amber" : "green";
}

/** ISO date yyyy-mm-dd to dd/mm/aaaa, without going through Date (no time zones). */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split("-");
  return `${day}/${month}/${year}`;
}

// ---- SAMPLE DATA (replaceable by the API client) ----

const PLANNED_WEEKS = [2, 3, 5, 6, 8, 36, 4] as const;

function samplePhases(active: readonly number[], pause: readonly number[]): PhaseTiming[] {
  return PLANNED_WEEKS.map((plannedWeeks, i) => ({
    phase: (i + 1) as PlannedPhase,
    plannedWeeks,
    activeWeeks: active[i],
    pausedWeeks: pause[i],
  }));
}

const PLANS: readonly TimingPlan[] = [
  {
    code: "PRY-EJ-001",
    currentPhase: 3,
    phases: samplePhases([3, 4, 4, 0, 0, 0, 0], [0, 3, 1, 0, 0, 0, 0]),
    pauses: [
      { from: "2026-08-03", to: "2026-08-10", phase: 3, reason: "client-wait", weeks: 1 },
      { from: "2026-05-04", to: "2026-05-25", phase: 2, reason: "internal-decision", weeks: 3 },
    ],
    activePause: null,
    totalActiveWeeks: 11,
    totalPlannedWeeks: 64,
    totalPausedWeeks: 4,
    calendarWeeks: 15,
    deviationWeeks: 1,
  },
  {
    code: "PRY-EJ-003",
    currentPhase: 6,
    phases: samplePhases([2, 3, 5, 6, 8, 30, 0], [0, 0, 0, 1, 0, 2, 0]),
    pauses: [
      { from: "2026-10-12", to: null, phase: 6, reason: "authority-wait", weeks: 2 },
      { from: "2026-03-02", to: "2026-03-09", phase: 4, reason: "client-wait", weeks: 1 },
    ],
    activePause: { from: "2026-10-12", reason: "authority-wait", expectedResumption: "2026-11-09" },
    totalActiveWeeks: 54,
    totalPlannedWeeks: 64,
    totalPausedWeeks: 3,
    calendarWeeks: 57,
    deviationWeeks: 0,
  },
  {
    code: "PRY-EJ-004",
    currentPhase: 2,
    phases: samplePhases([2, 1, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0]),
    pauses: [],
    activePause: null,
    totalActiveWeeks: 3,
    totalPlannedWeeks: 64,
    totalPausedWeeks: 0,
    calendarWeeks: 3,
    deviationWeeks: 0,
  },
  {
    code: "PRY-EJ-005",
    currentPhase: 5,
    phases: samplePhases([2, 3, 5, 6, 9, 0, 0], [0, 0, 0, 0, 0, 0, 0]),
    pauses: [],
    activePause: null,
    totalActiveWeeks: 25,
    totalPlannedWeeks: 64,
    totalPausedWeeks: 0,
    calendarWeeks: 25,
    deviationWeeks: 1,
  },
  {
    code: "PRY-EJ-006",
    currentPhase: 4,
    phases: samplePhases([2, 3, 5, 5, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0]),
    pauses: [],
    activePause: null,
    totalActiveWeeks: 15,
    totalPlannedWeeks: 64,
    totalPausedWeeks: 0,
    calendarWeeks: 15,
    deviationWeeks: -1,
  },
];

// ---- API client (RGB-23 B, docs/plans/RGB-23/contract-real-timing.md) ----

interface ApiPhaseTiming {
  phase: PlannedPhase;
  planned_weeks: number;
  active_weeks: number;
  paused_weeks: number;
}

interface ApiTimingPause {
  from: string;
  to: string | null;
  phase: PlannedPhase;
  reason: string;
  weeks: number;
}

interface ApiTimingPlan {
  code: string;
  current_phase: PlannedPhase;
  phases: ApiPhaseTiming[];
  pauses: ApiTimingPause[];
  active_pause: { from: string; reason: string; expected_resumption: string } | null;
  total_active_weeks: number;
  total_planned_weeks: number;
  total_paused_weeks: number;
  calendar_weeks: number;
  deviation_weeks: number;
}

function timingFromApi(body: ApiTimingPlan): TimingPlan {
  return {
    code: body.code,
    currentPhase: body.current_phase,
    phases: body.phases.map((p) => ({
      phase: p.phase,
      plannedWeeks: p.planned_weeks,
      activeWeeks: p.active_weeks,
      pausedWeeks: p.paused_weeks,
    })),
    pauses: body.pauses.map((p) => ({ from: p.from, to: p.to, phase: p.phase, reason: reasonFromApi(p.reason), weeks: p.weeks })),
    activePause: body.active_pause && {
      from: body.active_pause.from,
      reason: reasonFromApi(body.active_pause.reason),
      expectedResumption: body.active_pause.expected_resumption,
    },
    totalActiveWeeks: body.total_active_weeks,
    totalPlannedWeeks: body.total_planned_weeks,
    totalPausedWeeks: body.total_paused_weeks,
    calendarWeeks: body.calendar_weeks,
    deviationWeeks: body.deviation_weeks,
  };
}

// ---- Public function ----

/**
 * The `PRY-EJ-*` samples answer from the sample data above (null for the ones in phase 0). Any other
 * project is asked to `GET /api/projects/{code}/timing`: its 404 `timing_not_available` (opportunity or
 * no confirmed plan) is null; any other failure is thrown as is (an `ApiError`). Returns copies.
 */
export async function fetchTimingPlan(code: string, request: ApiRequest = defaultRequest): Promise<TimingPlan | null> {
  if (!isSampleProject(code)) {
    try {
      return timingFromApi(await request<ApiTimingPlan>(`/api/projects/${encodeURIComponent(code)}/timing`));
    } catch (error) {
      if (error instanceof ApiError && error.status === 404 && error.code === "timing_not_available") return null;
      throw error;
    }
  }
  const plan = PLANS.find((p) => p.code === code);
  if (!plan) return null;
  return {
    ...plan,
    phases: plan.phases.map((f) => ({ ...f })),
    pauses: plan.pauses.map((p) => ({ ...p })),
    activePause: plan.activePause ? { ...plan.activePause } : null,
  };
}
