import { ApiError } from "@/lib/api";
import { fetchTimingPlan, type TimingPlan } from "@/lib/timing";

/** The 200 example of docs/plans/RGB-23/contract-real-timing.md (fictitious project). */
const CONTRACT_EXAMPLE = {
  code: "PRY-2026-005",
  current_phase: 3,
  phases: [
    { phase: 1, planned_weeks: 2, active_weeks: 2.1, paused_weeks: 0.0 },
    { phase: 2, planned_weeks: 3, active_weeks: 3.0, paused_weeks: 1.0 },
    { phase: 3, planned_weeks: 6, active_weeks: 1.4, paused_weeks: 0.0 },
    { phase: 4, planned_weeks: 8, active_weeks: 0.0, paused_weeks: 0.0 },
    { phase: 5, planned_weeks: 9, active_weeks: 0.0, paused_weeks: 0.0 },
    { phase: 6, planned_weeks: 40, active_weeks: 0.0, paused_weeks: 0.0 },
    { phase: 7, planned_weeks: 5, active_weeks: 0.0, paused_weeks: 0.0 },
  ],
  pauses: [{ from: "2026-11-02", to: "2026-11-09", phase: 2, reason: "client_wait", weeks: 1.0 }],
  active_pause: null,
  total_active_weeks: 6.5,
  total_planned_weeks: 73,
  total_paused_weeks: 1.0,
  calendar_weeks: 7.5,
  deviation_weeks: 0.4,
};

const answer = (body: unknown) => jest.fn().mockResolvedValue(body);
const fail = (error: unknown) => jest.fn().mockRejectedValue(error);

describe("fetchTimingPlan · real projects (GET /api/projects/{code}/timing, RGB-23 B)", () => {
  it("asks GET /api/projects/{code}/timing", async () => {
    const request = answer(CONTRACT_EXAMPLE);
    await fetchTimingPlan("PRY-2026-005", request);
    expect(request).toHaveBeenCalledTimes(1);
    expect(request).toHaveBeenCalledWith("/api/projects/PRY-2026-005/timing");
  });

  it("encodes the project code in the path", async () => {
    const request = answer(CONTRACT_EXAMPLE);
    await fetchTimingPlan("A/B 1", request);
    expect(request).toHaveBeenCalledWith("/api/projects/A%2FB%201/timing");
  });

  it("translates the contract example into the TimingPlan of the front, numbers as they are", async () => {
    const plan = await fetchTimingPlan("PRY-2026-005", answer(CONTRACT_EXAMPLE));
    const expected: TimingPlan = {
      code: "PRY-2026-005",
      currentPhase: 3,
      phases: [
        { phase: 1, plannedWeeks: 2, activeWeeks: 2.1, pausedWeeks: 0 },
        { phase: 2, plannedWeeks: 3, activeWeeks: 3, pausedWeeks: 1 },
        { phase: 3, plannedWeeks: 6, activeWeeks: 1.4, pausedWeeks: 0 },
        { phase: 4, plannedWeeks: 8, activeWeeks: 0, pausedWeeks: 0 },
        { phase: 5, plannedWeeks: 9, activeWeeks: 0, pausedWeeks: 0 },
        { phase: 6, plannedWeeks: 40, activeWeeks: 0, pausedWeeks: 0 },
        { phase: 7, plannedWeeks: 5, activeWeeks: 0, pausedWeeks: 0 },
      ],
      pauses: [{ from: "2026-11-02", to: "2026-11-09", phase: 2, reason: "client-wait", weeks: 1 }],
      activePause: null,
      totalActiveWeeks: 6.5,
      totalPlannedWeeks: 73,
      totalPausedWeeks: 1,
      calendarWeeks: 7.5,
      deviationWeeks: 0.4,
    };
    expect(plan).toEqual(expected);
  });

  it.each([
    ["client_wait", "client-wait"],
    ["authority_wait", "authority-wait"],
    ["internal_decision", "internal-decision"],
    ["other", "other"],
    ["something_new", "other"],
  ])("translates the back reason %s into %s in the history and the active pause", async (back, front) => {
    const plan = await fetchTimingPlan(
      "PRY-2026-005",
      answer({
        ...CONTRACT_EXAMPLE,
        pauses: [{ from: "2026-11-30", to: null, phase: 3, reason: back, weeks: 1.3 }],
        active_pause: { from: "2026-11-30", reason: back, expected_resumption: "2026-12-21" },
      }),
    );
    expect(plan!.pauses[0].reason).toBe(front);
    expect(plan!.activePause).toEqual({ from: "2026-11-30", reason: front, expectedResumption: "2026-12-21" });
  });

  it("keeps the ongoing pause (to null) and the order of the history (most recent first)", async () => {
    const plan = await fetchTimingPlan(
      "PRY-2026-005",
      answer({
        ...CONTRACT_EXAMPLE,
        pauses: [
          { from: "2026-11-30", to: null, phase: 3, reason: "authority_wait", weeks: 1.3 },
          { from: "2026-11-02", to: "2026-11-09", phase: 2, reason: "client_wait", weeks: 1.0 },
        ],
        active_pause: { from: "2026-11-30", reason: "authority_wait", expected_resumption: "2026-12-21" },
      }),
    );
    expect(plan!.pauses.map((p) => [p.from, p.to])).toEqual([
      ["2026-11-30", null],
      ["2026-11-02", "2026-11-09"],
    ]);
  });

  it("an empty history stays empty", async () => {
    const plan = await fetchTimingPlan("PRY-2026-005", answer({ ...CONTRACT_EXAMPLE, pauses: [], total_paused_weeks: 0 }));
    expect(plan!.pauses).toEqual([]);
    expect(plan!.totalPausedWeeks).toBe(0);
  });

  it("phase 7 (Cierre) as the current phase", async () => {
    const plan = await fetchTimingPlan("PRY-2026-005", answer({ ...CONTRACT_EXAMPLE, current_phase: 7 }));
    expect(plan!.currentPhase).toBe(7);
  });

  it("404 timing_not_available (opportunity or no confirmed plan) is «no plan»: null", async () => {
    const request = fail(new ApiError(404, "timing_not_available", "El proyecto no tiene plan confirmado."));
    expect(await fetchTimingPlan("PRY-2026-005", request)).toBeNull();
  });

  it("404 project_not_found is not «no plan»: it throws the ApiError", async () => {
    const error = new ApiError(404, "project_not_found", "No existe el proyecto PRY-2026-005.");
    await expect(fetchTimingPlan("PRY-2026-005", fail(error))).rejects.toBe(error);
  });

  it.each([
    [500, "unexpected_error"],
    [403, "forbidden"],
    [0, "network_error"],
  ])("any other error (%i %s) is thrown as the ApiError", async (status, code) => {
    const error = new ApiError(status, code, "Fallo de prueba.");
    await expect(fetchTimingPlan("PRY-2026-005", fail(error))).rejects.toBe(error);
  });

  it("a non-ApiError failure is not swallowed either", async () => {
    await expect(fetchTimingPlan("PRY-2026-005", fail(new TypeError("boom")))).rejects.toThrow("boom");
  });

  it.each(["PRY-EJ-001", "PRY-EJ-002", "PRY-EJ-003", "PRY-EJ-007"])(
    "the sample %s keeps its sample data and never asks the API",
    async (code) => {
      const request = jest.fn();
      await fetchTimingPlan(code, request);
      expect(request).not.toHaveBeenCalled();
    },
  );
});
