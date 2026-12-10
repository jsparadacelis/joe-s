/**
 * RGB-16 audit fix: with phase 0 already closed (the project was promoted), the phase page shows
 * the scoring and the baseline plan that were frozen, in read-only mode. It reads them from
 * `GET /api/projects/{code}/scoring` and `GET /api/projects/{code}/plan` only for a real project
 * and only when viewing phase 0.
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import PhasePage from "@/app/projects/[code]/phase/[phase]/page";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/phase/0",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const CRITERIA = ["client_fit", "location", "typology", "budget", "timeline", "source", "probability"];
const weights = Object.fromEntries(CRITERIA.map((c) => [c, 1]));
const SCORING = {
  project_code: "PRY-2026-001",
  version: 1,
  ratings: Object.fromEntries(CRITERIA.map((c) => [c, 3])),
  weights,
  threshold: 60,
  score: 60,
  recommendation: "pursue",
  scored_by: "Test user",
  scored_at: "2026-10-24T10:00:00Z",
  history: [{ version: 1, score: 60, recommendation: "pursue", scored_at: "2026-10-24T10:00:00Z" }],
};
const WEEKS_OBJECT = { "1": 2, "2": 4, "3": 6, "4": 8, "5": 10, "6": 12, "7": 14 };
const PLAN = {
  project_type: "single_family_house",
  scale: "medium",
  weeks_by_phase: WEEKS_OBJECT,
  total: 56,
  confirmed_at: "2026-10-24T10:00:00Z",
  confirmed_by: "Test user",
};

const reply = (status: number, body: unknown) => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string, phase: string) => PhasePage({ params: Promise.resolve({ code, phase }) });

function stubApi({
  currentPhase = 1,
  scoringReply = reply(200, SCORING),
  planReply = reply(200, PLAN),
}: {
  currentPhase?: number;
  scoringReply?: ReturnType<typeof reply>;
  planReply?: ReturnType<typeof reply>;
} = {}) {
  const calls: string[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string) => {
    const u = String(url);
    calls.push(u);
    if (u.endsWith("/scoring")) return scoringReply;
    if (u.endsWith("/plan")) return planReply;
    return reply(200, {
      code: "PRY-2026-001",
      name: "Test house",
      current_phase: currentPhase,
      project_type: "single_family_house",
    });
  }) as unknown as typeof fetch;
  return { calls, restore: () => (globalThis.fetch = original) };
}

let restore: () => void = () => undefined;
afterEach(() => restore());

const panel = () => screen.getByRole("heading", { name: "Scoring y plan congelados" });

describe("phase 0 closed: frozen scoring and plan", () => {
  it("shows the score, the threshold and the recommendation that were frozen", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-001", "0"));

    expect(panel()).toBeInTheDocument();
    expect(screen.getByText("60,0")).toBeInTheDocument();
    expect(screen.getByText("60")).toBeInTheDocument();
    expect(screen.getByText("perseguir")).toBeInTheDocument();
    expect(stub.calls.some((c) => c.endsWith("/api/projects/PRY-2026-001/scoring"))).toBe(true);
    expect(stub.calls.some((c) => c.endsWith("/api/projects/PRY-2026-001/plan"))).toBe(true);
  });

  it("shows the seven weeks of the baseline plan and its total, read-only", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-001", "0"));

    expect(screen.getByRole("table", { name: "Plan de la línea base" })).toBeInTheDocument();
    expect(screen.getByText("Total: 56 semanas")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Cierre" })).toBeInTheDocument();
    expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Promover/ })).not.toBeInTheDocument();
  });

  it("says so when the opportunity had no saved scoring", async () => {
    const stub = stubApi({
      scoringReply: reply(404, { detail: { code: "scoring_not_found", message: "La oportunidad aún no tiene scoring." } }),
    });
    restore = stub.restore;
    render(await page("PRY-2026-001", "0"));

    expect(panel()).toBeInTheDocument();
    expect(screen.getByText("No hay scoring guardado.")).toBeInTheDocument();
  });

  it("an API failure is a notice and never takes the page down", async () => {
    const stub = stubApi({
      scoringReply: reply(500, { detail: { code: "unexpected_error", message: "El servidor falló." } }),
    });
    restore = stub.restore;
    render(await page("PRY-2026-001", "0"));

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron cargar el scoring y el plan congelados.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("does not ask for the frozen summary in other phases", async () => {
    const stub = stubApi({ currentPhase: 2 });
    restore = stub.restore;
    render(await page("PRY-2026-001", "2"));

    expect(screen.queryByRole("heading", { name: "Scoring y plan congelados" })).not.toBeInTheDocument();
    expect(stub.calls.some((c) => c.endsWith("/scoring") || c.endsWith("/plan"))).toBe(false);
  });

  it("does not ask for it for a sample project", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-EJ-001", "0"));

    expect(screen.queryByRole("heading", { name: "Scoring y plan congelados" })).not.toBeInTheDocument();
    expect(stub.calls).toEqual([]);
  });

  it("has no axe violations", async () => {
    const stub = stubApi();
    restore = stub.restore;
    const { container } = render(await page("PRY-2026-001", "0"));
    expect(await axe(container)).toHaveNoViolations();
  });
});
