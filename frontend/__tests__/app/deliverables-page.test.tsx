/**
 * RGB-36 · `app/projects/[code]/deliverables/page.tsx`:
 *   title = project name, description «<code> · Entregables», metadata title «Entregables», unknown project -> notFound().
 *   A real project reads `GET /api/projects/{code}/deliverables` once, on the server, and renders the screen with the
 *   project's current phase; a failure shows «No se pudieron cargar los entregables.» plus the reason (role="alert") and
 *   the page stays. A PRY-EJ sample uses the simulated API: never the network.
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import DeliverablesPage, { metadata } from "@/app/projects/[code]/deliverables/page";
import { API_DELIVERABLE_APPROVED, API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW, API_DELIVERABLE_ISSUED } from "../helpers/deliverable-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/deliverables",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const reply = (status: number, body: unknown) => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string) => DeliverablesPage({ params: Promise.resolve({ code }) });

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
  currentPhase = 3,
  deliverablesReply = reply(200, [API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW, API_DELIVERABLE_APPROVED, API_DELIVERABLE_ISSUED]),
}: { currentPhase?: number; deliverablesReply?: ReturnType<typeof reply> } = {}) {
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET" });
    if (u.endsWith("/deliverables")) return deliverablesReply;
    return reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: currentPhase, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
}

const deliverableCalls = () => calls.filter((c) => c.url.includes("/deliverables"));

describe("/projects/[code]/deliverables", () => {
  it("shows the project name, the code and the deliverables read from the API", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    expect(deliverableCalls()).toEqual([{ url: expect.stringMatching(/\/api\/projects\/PRY-2026-001\/deliverables$/), method: "GET" }]);
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByText("PRY-2026-001 · Entregables")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Entregables del proyecto" })).toBeInTheDocument();
    expect(screen.getByText("Planos de planta (ejemplo)")).toBeInTheDocument();
  });

  it("passes the project's current phase to the screen", async () => {
    stubApi({ currentPhase: 5 });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("form", { name: "Nuevo entregable" })).toHaveTextContent("5 · Proyecto de ejecución");
  });

  it("has the page title «Entregables»", () => {
    expect(metadata.title).toBe("Entregables");
  });

  it("a failure shows «No se pudieron cargar los entregables.» with the reason, and the page stays", async () => {
    stubApi({ deliverablesReply: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron cargar los entregables.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("a project that does not exist is a 404", async () => {
    globalThis.fetch = (async () => reply(404, { detail: { code: "project_not_found", message: "No existe." } })) as unknown as typeof fetch;
    await expect(page("PRY-NOPE")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("a PRY-EJ sample uses the simulated API: all seven states and no network", async () => {
    stubApi();
    render(await page("PRY-EJ-003"));
    expect(calls).toEqual([]);
    const table = screen.getByRole("table", { name: "Entregables del proyecto" });
    for (const state of ["Borrador", "En revisión", "Aprobado", "Emitido", "Subsanado", "Final", "Archivado"]) {
      expect(table).toHaveTextContent(state);
    }
  });

  it("a sample without deliverables shows the empty table message", async () => {
    stubApi();
    render(await page("PRY-EJ-002"));
    expect(calls).toEqual([]);
    expect(screen.getByText("Aún no hay entregables. Crea el primero con el formulario de abajo.")).toBeInTheDocument();
  });

  it("no accessibility violations", async () => {
    stubApi();
    const { container } = render(<main>{await page("PRY-2026-001")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
