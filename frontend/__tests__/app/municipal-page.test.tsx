/**
 * RGB-37 · `app/projects/[code]/municipal/page.tsx` (default export, plus `metadata`):
 *   title = project name, description «<code> · Trámite municipal», metadata title «Trámite municipal», unknown
 *   project -> notFound(). It reads, on the server, the procedure through municipalApiFor(code) and the deliverables
 *   through deliverablesApiFor(code) (names and issued ones), and renders `MunicipalScreen`.
 *   - Procedure failing: «No se pudo cargar el trámite municipal.» plus the reason (role="alert"); the title stays.
 *   - Deliverables failing: the procedure still shows; deliverables are then named «Entregable».
 *   - A PRY-EJ sample uses the simulated APIs: never the network.
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import MunicipalPage, { metadata } from "@/app/projects/[code]/municipal/page";
import { API_GRANTED, ISSUED_BASIC } from "../helpers/municipal-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/municipal",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

type Reply = { ok: boolean; status: number; text: () => Promise<string> };
const reply = (status: number, body: unknown): Reply => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string) => MunicipalPage({ params: Promise.resolve({ code }) });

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
  municipal = reply(200, { procedure: API_GRANTED, can_present: false }),
  deliverables = reply(200, [ISSUED_BASIC]),
}: Partial<Record<"municipal" | "deliverables", Reply>> = {}) {
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET" });
    if (u.endsWith("/municipal")) return municipal;
    if (u.endsWith("/deliverables")) return deliverables;
    return reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: 4, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
}

describe("/projects/[code]/municipal", () => {
  it("shows the project and its procedure read from the API", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    const paths = calls.map((c) => `${c.method} ${new URL(c.url).pathname}`);
    expect(paths).toContain("GET /api/projects/PRY-2026-001/municipal");
    expect(paths).toContain("GET /api/projects/PRY-2026-001/deliverables");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByText("PRY-2026-001 · Trámite municipal")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Condiciones de la licencia" })).toHaveTextContent(API_GRANTED.license_conditions[0]);
    expect(screen.getByRole("link", { name: "Versión emitida: Proyecto básico (ejemplo) v1" })).toBeInTheDocument();
  });

  it("has the page title «Trámite municipal»", () => {
    expect(metadata.title).toBe("Trámite municipal");
  });

  it("a failure reading the procedure shows the reason and the page stays", async () => {
    stubApi({ municipal: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudo cargar el trámite municipal.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("failing deliverables do not hide the procedure", async () => {
    stubApi({ deliverables: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("link", { name: "Versión emitida: Entregable v1" })).toBeInTheDocument();
  });

  it("a project that does not exist is a 404", async () => {
    globalThis.fetch = (async () => reply(404, { detail: { code: "project_not_found", message: "No existe." } })) as unknown as typeof fetch;
    await expect(page("PRY-NOPE")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("the PRY-EJ-006 sample offers to present the procedure without the network", async () => {
    stubApi();
    render(await page("PRY-EJ-006"));
    expect(calls).toEqual([]);
    expect(screen.getByRole("form", { name: "Presentar trámite" })).toBeInTheDocument();
  });

  it("the PRY-EJ-005 sample shows a granted license", async () => {
    stubApi();
    render(await page("PRY-EJ-005"));
    expect(calls).toEqual([]);
    expect(screen.getByRole("list", { name: "Condiciones de la licencia" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Historial de requerimientos" })).toBeInTheDocument();
  });

  it("no accessibility violations", async () => {
    stubApi();
    const { container } = render(<main>{await page("PRY-2026-001")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
