/**
 * RGB-39 · `app/projects/[code]/risks/page.tsx` (default export, plus `metadata`):
 *   title = project name, description «<code> · Riesgos», metadata title «Riesgos», unknown project -> notFound().
 *   It reads, on the server and through risksApiFor(code) (from `@/lib/risks`): the risks, the decisions, the study
 *   members and the project's active alerts, and renders `RisksScreen`.
 *   - Risks or decisions failing: «No se pudieron cargar los riesgos y las decisiones.» plus the reason (role="alert");
 *     the page (title) stays.
 *   - Alerts failing: the register still shows, with «No se pudieron cargar las alertas de la ficha.»
 *   - Members failing: the register still shows (owners then read «Persona desconocida»).
 *   - A PRY-EJ sample uses the simulated API: never the network.
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import RisksPage, { metadata } from "@/app/projects/[code]/risks/page";
import {
  ALERTS,
  API_DECISION_FIRST,
  API_DECISION_SECOND,
  API_DECISION_THIRD,
  API_ISSUE_OPEN,
  API_RISK_OPEN,
  API_RISK_PROPOSED,
  MEMBERS,
} from "../helpers/risk-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/risks",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

type Reply = { ok: boolean; status: number; text: () => Promise<string> };
const reply = (status: number, body: unknown): Reply => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string) => RisksPage({ params: Promise.resolve({ code }) });

let original: typeof fetch;
let calls: { url: string; method: string }[] = [];
beforeEach(() => {
  original = globalThis.fetch;
  calls = [];
});
afterEach(() => {
  globalThis.fetch = original;
});

function stubApi({
  risks = reply(200, [API_RISK_OPEN, API_RISK_PROPOSED, API_ISSUE_OPEN]),
  decisions = reply(200, [API_DECISION_FIRST, API_DECISION_SECOND, API_DECISION_THIRD]),
  members = reply(200, { members: MEMBERS }),
  alerts = reply(200, { alerts: ALERTS }),
}: Partial<Record<"risks" | "decisions" | "members" | "alerts", Reply>> = {}) {
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET" });
    if (u.endsWith("/risks")) return risks;
    if (u.endsWith("/decisions")) return decisions;
    if (u.endsWith("/api/members")) return members;
    if (u.endsWith("/alerts")) return alerts;
    return reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: 3, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
}

describe("/projects/[code]/risks", () => {
  it("shows the project, its risks, its decisions and its alerts read from the API", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    const paths = calls.map((c) => `${c.method} ${new URL(c.url).pathname}`);
    for (const path of [
      "GET /api/projects/PRY-2026-001/risks",
      "GET /api/projects/PRY-2026-001/decisions",
      "GET /api/members",
      "GET /api/projects/PRY-2026-001/alerts",
    ]) {
      expect(paths).toContain(path);
    }
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByText("PRY-2026-001 · Riesgos")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Riesgos e incidencias del proyecto" })).toHaveTextContent(API_ISSUE_OPEN.description);
    expect(screen.getByRole("table", { name: "Decisiones del proyecto" })).toHaveTextContent(API_DECISION_THIRD.summary);
    expect(screen.getByRole("list", { name: "Alertas activas de la ficha" })).toHaveTextContent(ALERTS[1].message);
    expect(screen.getByRole("table", { name: "Riesgos e incidencias del proyecto" })).toHaveTextContent("arquitecta@ejemplo.example");
  });

  it("has the page title «Riesgos»", () => {
    expect(metadata.title).toBe("Riesgos");
  });

  it.each(["risks", "decisions"] as const)("a failure reading the %s shows the reason and the page stays", async (which) => {
    stubApi({ [which]: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron cargar los riesgos y las decisiones.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("failing alerts do not hide the register", async () => {
    stubApi({ alerts: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("table", { name: "Riesgos e incidencias del proyecto" })).toBeInTheDocument();
    expect(screen.getByText("No se pudieron cargar las alertas de la ficha.")).toBeInTheDocument();
  });

  it("failing members do not hide the register", async () => {
    stubApi({ members: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("table", { name: "Riesgos e incidencias del proyecto" })).toHaveTextContent("Persona desconocida");
  });

  it("a project that does not exist is a 404", async () => {
    globalThis.fetch = (async () => reply(404, { detail: { code: "project_not_found", message: "No existe." } })) as unknown as typeof fetch;
    await expect(page("PRY-NOPE")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("a PRY-EJ sample uses the simulated API: every status, alerts and decisions, and no network", async () => {
    stubApi();
    render(await page("PRY-EJ-001"));
    expect(calls).toEqual([]);
    const risks = screen.getByRole("table", { name: "Riesgos e incidencias del proyecto" });
    for (const text of ["Propuesto", "Abierto", "Cerrado", "Descartado", "Riesgo", "Incidencia"]) expect(risks).toHaveTextContent(text);
    expect(screen.getByRole("table", { name: "Decisiones del proyecto" })).toHaveTextContent("Sustituida por");
    expect(screen.getByRole("list", { name: "Alertas activas de la ficha" })).toBeInTheDocument();
  });

  it("an empty sample shows both empty registers", async () => {
    stubApi();
    render(await page("PRY-EJ-003"));
    expect(calls).toEqual([]);
    expect(screen.getByText("Aún no hay riesgos ni incidencias. Registra el primero con el formulario de abajo.")).toBeInTheDocument();
    expect(screen.getByText("Aún no hay decisiones registradas.")).toBeInTheDocument();
  });

  it("no accessibility violations", async () => {
    stubApi();
    const { container } = render(<main>{await page("PRY-2026-001")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
