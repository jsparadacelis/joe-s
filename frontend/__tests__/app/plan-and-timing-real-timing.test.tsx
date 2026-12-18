import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import PlanAndTimingPage from "@/app/projects/[code]/plan-and-timing/page";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-005/plan-and-timing",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const page = (code: string) => PlanAndTimingPage({ params: Promise.resolve({ code }) });

/** The 200 example of docs/plans/RGB-23/contract-real-timing.md (fictitious project). */
const TIMING = {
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

/** Same project, paused since 30/11 in phase 3 (the ongoing pause is in the history with `to: null`). */
const PAUSED_TIMING = {
  ...TIMING,
  pauses: [
    { from: "2026-11-30", to: null, phase: 3, reason: "authority_wait", weeks: 1.3 },
    { from: "2026-11-02", to: "2026-11-09", phase: 2, reason: "client_wait", weeks: 1.0 },
  ],
  active_pause: { from: "2026-11-30", reason: "authority_wait", expected_resumption: "2026-12-21" },
  total_paused_weeks: 2.3,
  calendar_weeks: 8.8,
};

const CLOSED_PAUSE = {
  id: "p0",
  phase: 2,
  reason: "client_wait",
  started_on: "2026-11-02",
  expected_resumption: "2026-11-09",
  resumed_on: "2026-11-09",
  overdue: false,
  days_overdue: 0,
};
const OPEN_PAUSE = {
  id: "p1",
  phase: 3,
  reason: "authority_wait",
  started_on: "2026-11-30",
  expected_resumption: "2026-12-21",
  resumed_on: null,
  overdue: false,
  days_overdue: 0,
};

type Answer = { status: number; body: unknown } | "network-error";

interface Stub {
  phase?: number;
  timing?: Answer;
  pauses?: Answer;
  milestone?: Answer;
}

const ok = (body: unknown): Answer => ({ status: 200, body });
const error = (status: number, code: string, message: string): Answer => ({ status, body: { detail: { code, message } } });

/** Answers the project, timing, pauses and next-milestone endpoints like the API (RGB-13, 21, 11 B and 23 B). */
function stubApi({
  phase = 3,
  timing = ok(TIMING),
  pauses = ok({ active: null, history: [CLOSED_PAUSE] }),
  milestone = ok({ name: "Design review (sample)", due_on: "2026-12-18", can_edit: true }),
}: Stub = {}) {
  const calls: string[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string) => {
    const path = String(url);
    calls.push(path);
    let answer: Answer = ok({ code: "PRY-2026-005", name: "Sample library", current_phase: phase });
    if (path.endsWith("/timing")) answer = timing;
    else if (path.endsWith("/pauses")) answer = pauses;
    else if (path.endsWith("/next-milestone")) answer = milestone;
    if (answer === "network-error") throw new TypeError("Failed to fetch");
    const { status, body } = answer;
    return { ok: status >= 200 && status < 300, status, text: async () => JSON.stringify(body) };
  }) as unknown as typeof fetch;
  return { calls, restore: () => (globalThis.fetch = original) };
}

let restore: () => void = () => undefined;
afterEach(() => restore());

const text = () => document.body.textContent ?? "";
const NOT_CONFIRMED = "El plan base de semanas todavía no está confirmado.";

describe("«Plan y tiempos» with the real timing (RGB-23 B)", () => {
  it("asks GET /api/projects/{code}/timing for a real project", async () => {
    const stub = stubApi();
    restore = stub.restore;
    await page("PRY-2026-005");
    expect(stub.calls.some((c) => c.endsWith("/api/projects/PRY-2026-005/timing"))).toBe(true);
  });

  it("a real project with a confirmed plan shows the real summary, never «todavía no está confirmado»", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByText(/6,5\s*\/\s*73\s*sem/)).toBeInTheDocument();
    expect(screen.getByText(/(^|\s)1\s*sem en pausa/)).toBeInTheDocument();
    expect(screen.getByText(/7,5\s*sem de calendario/)).toBeInTheDocument();
    expect(screen.getByText(/\+0,4\s*sem de desviación/)).toBeInTheDocument();
    expect(text()).not.toContain(NOT_CONFIRMED);
    expect(screen.queryByText("Sin calcular")).not.toBeInTheDocument();
    expect(screen.queryByText("Sin plan hasta promover")).not.toBeInTheDocument();
  });

  it("shows the consumption per phase with the real weeks (7 bars, current phase 1,4 of 6)", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    const table = screen.getByRole("table", { name: "Plan, semanas activas, pausa y consumo por fase" });
    expect(within(table).getAllByRole("progressbar")).toHaveLength(7);
    const third = within(table).getAllByRole("row")[3];
    expect(within(third).getAllByRole("cell").slice(1, 4).map((c) => c.textContent)).toEqual(["6", "1,4", "0"]);
  });

  it("keeps the next milestone editor and the pause manager", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByRole("heading", { name: "Próximo hito" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar próximo hito" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Pausar proyecto" })).toBeInTheDocument();
  });

  it("one single pause history (the timing one, with weeks), not two", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    const histories = screen.getAllByRole("table", { name: "Historial de pausas del proyecto" });
    expect(histories).toHaveLength(1);
    expect(within(histories[0]).getByRole("columnheader", { name: "Semanas" })).toBeInTheDocument();
    expect(within(histories[0]).getAllByRole("row")[1]).toHaveTextContent("02/11/2026 – 09/11/2026");
  });

  it("an empty history says «Sin pausas registradas» once", async () => {
    const stub = stubApi({
      timing: ok({ ...TIMING, pauses: [], total_paused_weeks: 0, calendar_weeks: 6.5 }),
      pauses: ok({ active: null, history: [] }),
    });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getAllByText("Sin pausas registradas")).toHaveLength(1);
  });

  describe("paused project", () => {
    const paused = () => stubApi({ timing: ok(PAUSED_TIMING), pauses: ok({ active: OPEN_PAUSE, history: [CLOSED_PAUSE] }) });

    it("the summary says «Reloj parado» as text and shows no traffic light for the frozen phase", async () => {
      const stub = paused();
      restore = stub.restore;
      render(await page("PRY-2026-005"));
      // Once in the summary card and once in the current-phase row of the table.
      expect(screen.getAllByText("Reloj parado")).toHaveLength(2);
      expect(text()).toMatch(/no avanzan/);
      // Nor in the per-phase table: the frozen current phase has no traffic light.
      const table = screen.getByRole("table", { name: "Plan, semanas activas, pausa y consumo por fase" });
      const current = within(table).getAllByRole("row")[3];
      expect(within(current).getByText("Reloj parado")).toBeInTheDocument();
      expect(within(current).queryByText("En plazo")).not.toBeInTheDocument();
    });

    it("the ongoing pause is in the history as «en curso» with its weeks", async () => {
      const stub = paused();
      restore = stub.restore;
      render(await page("PRY-2026-005"));
      const history = screen.getByRole("table", { name: "Historial de pausas del proyecto" });
      const first = within(history).getAllByRole("row")[1];
      expect(first).toHaveTextContent("30/11/2026 – en curso");
      expect(first).toHaveTextContent("Espera de organismo");
      expect(first).toHaveTextContent("1,3");
    });

    it("the active pause is described once (pause manager with «Reanudar»), not also in a summary notice", async () => {
      const stub = paused();
      restore = stub.restore;
      render(await page("PRY-2026-005"));
      expect(screen.getByRole("heading", { name: "Pausa activa" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Reanudar" })).toBeInTheDocument();
      expect(screen.queryByRole("status")).not.toBeInTheDocument();
      expect(screen.getAllByText("21/12/2026")).toHaveLength(1);
    });

    it("no accessibility violations", async () => {
      const stub = paused();
      restore = stub.restore;
      const { container } = render(<main>{await page("PRY-2026-005")}</main>);
      expect(await axe(container)).toHaveNoViolations();
    });
  });

  it("phase 7 (Cierre) as the current phase", async () => {
    const stub = stubApi({ phase: 7, timing: ok({ ...TIMING, current_phase: 7 }) });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(text()).toMatch(/Fase actual · Cierre/);
    expect(screen.getAllByRole("progressbar")).toHaveLength(7);
  });

  it("404 timing_not_available after phase 0 keeps today's notice and the pause manager", async () => {
    const stub = stubApi({ timing: error(404, "timing_not_available", "El proyecto no tiene plan confirmado.") });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByText(NOT_CONFIRMED)).toBeInTheDocument();
    expect(screen.getByText("Sin calcular")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pausar proyecto" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Próximo hito" })).toBeInTheDocument();
  });

  it("phase 0: «Sin plan hasta promover» and the timing is not asked", async () => {
    const stub = stubApi({ phase: 0 });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByText("Sin plan hasta promover")).toBeInTheDocument();
    expect(stub.calls.some((c) => c.endsWith("/timing"))).toBe(false);
  });

  it.each([
    ["a server error", error(500, "unexpected_error", "Fallo de prueba del reloj."), "Fallo de prueba del reloj."],
    ["a 404 project_not_found", error(404, "project_not_found", "No existe el proyecto PRY-2026-005."), "No existe el proyecto PRY-2026-005."],
    ["a network failure", "network-error" as Answer, "No se pudo conectar con el servidor"],
  ])("%s loading the timing is an accessible alert, not a crash nor «no plan»", async (_name, timing, message) => {
    const stub = stubApi({ timing });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByRole("heading", { level: 1, name: "Sample library" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByText(NOT_CONFIRMED)).not.toBeInTheDocument();
    expect(screen.queryByText("Sin plan hasta promover")).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    // The editors do not depend on the timing: they stay.
    expect(screen.getByRole("heading", { name: "Próximo hito" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pausar proyecto" })).toBeInTheDocument();
  });

  it("if the pauses cannot be read the timing still shows and the failure is an alert", async () => {
    const stub = stubApi({ pauses: error(500, "unexpected_error", "Fallo de prueba de las pausas.") });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByText(/6,5\s*\/\s*73\s*sem/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Fallo de prueba de las pausas.");
    expect(screen.queryByRole("button", { name: "Pausar proyecto" })).not.toBeInTheDocument();
  });

  it("if the milestone cannot be read the timing and the pauses still show", async () => {
    const stub = stubApi({ milestone: error(500, "unexpected_error", "Fallo de prueba del hito.") });
    restore = stub.restore;
    render(await page("PRY-2026-005"));
    expect(screen.getByRole("alert")).toHaveTextContent("Fallo de prueba del hito.");
    expect(screen.getByText(/6,5\s*\/\s*73\s*sem/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pausar proyecto" })).toBeInTheDocument();
  });

  it("no accessibility violations with a plan", async () => {
    const stub = stubApi();
    restore = stub.restore;
    const { container } = render(<main>{await page("PRY-2026-005")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
