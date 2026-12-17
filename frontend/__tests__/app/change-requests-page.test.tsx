/**
 * RGB-38 · `app/projects/[code]/change-requests/page.tsx` (server component, default export + `metadata`):
 *   title = project name, description «<code> · Cambios», metadata title «Cambios», unknown project -> notFound().
 *   A real project reads, on the server, `GET /api/projects/{code}/change-requests` and
 *   `GET /api/projects/{code}/deliverables` once each (through changeRequestsApiFor(code).list / .deliverables) and
 *   renders <ChangeRequestsScreen>. If the change requests fail: «No se pudieron cargar los cambios.» plus the reason
 *   (role="alert") and the page stays. If only the deliverables fail, the register still shows (no deliverables to
 *   pick). A PRY-EJ sample uses the simulated API: never the network.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import ChangeRequestsPage, { metadata } from "@/app/projects/[code]/change-requests/page";
import {
  API_CHANGE_ANALYZED,
  API_CHANGE_APPROVED,
  API_CHANGE_PROPOSED,
  DELIVERABLE_PLANS,
} from "../helpers/change-request-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/change-requests",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const reply = (status: number, body: unknown) => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string) => ChangeRequestsPage({ params: Promise.resolve({ code }) });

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
  changesReply = reply(200, [API_CHANGE_PROPOSED, API_CHANGE_ANALYZED, API_CHANGE_APPROVED]),
  deliverablesReply = reply(200, [{ ...DELIVERABLE_PLANS, status: "draft", version: 1, phase: 3 }]),
}: { changesReply?: ReturnType<typeof reply>; deliverablesReply?: ReturnType<typeof reply> } = {}) {
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET" });
    if (u.endsWith("/change-requests")) return changesReply;
    if (u.endsWith("/deliverables")) return deliverablesReply;
    return reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: 3, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
}

const apiCalls = (suffix: string) => calls.filter((c) => c.url.endsWith(suffix));

describe("/projects/[code]/change-requests", () => {
  it("shows the project name, the code and the change register read from the API", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    expect(apiCalls("/change-requests")).toEqual([
      { url: expect.stringMatching(/\/api\/projects\/PRY-2026-001\/change-requests$/), method: "GET" },
    ]);
    expect(apiCalls("/deliverables")).toEqual([
      { url: expect.stringMatching(/\/api\/projects\/PRY-2026-001\/deliverables$/), method: "GET" },
    ]);
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByText("PRY-2026-001 · Cambios")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Cambios del proyecto" });
    expect(table).toHaveTextContent("Cambiar la carpintería exterior (ejemplo)");
    expect(table).toHaveTextContent("Aprobado");
  });

  it("offers the project's deliverables as affected documents", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    await userEvent.setup().click(screen.getByRole("button", { name: "Nuevo cambio" }));
    expect(screen.getByRole("checkbox", { name: DELIVERABLE_PLANS.name })).toBeInTheDocument();
  });

  it("has the page title «Cambios»", () => {
    expect(metadata.title).toBe("Cambios");
  });

  it("a failure shows «No se pudieron cargar los cambios.» with the reason, and the page stays", async () => {
    stubApi({ changesReply: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron cargar los cambios.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Cambios del proyecto" })).not.toBeInTheDocument();
  });

  it("if only the deliverables fail, the register still shows", async () => {
    stubApi({ deliverablesReply: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("table", { name: "Cambios del proyecto" })).toBeInTheDocument();
  });

  it("a project that does not exist is a 404", async () => {
    globalThis.fetch = (async () => reply(404, { detail: { code: "project_not_found", message: "No existe." } })) as unknown as typeof fetch;
    await expect(page("PRY-NOPE")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("a PRY-EJ sample uses the simulated API: all five states and no network", async () => {
    stubApi();
    render(await page("PRY-EJ-003"));
    expect(calls).toEqual([]);
    const table = screen.getByRole("table", { name: "Cambios del proyecto" });
    for (const state of ["Propuesto", "Analizado", "Aprobado", "Rechazado", "Implantado"]) {
      expect(table).toHaveTextContent(state);
    }
  });

  it("a sample without changes shows the empty message", async () => {
    stubApi();
    render(await page("PRY-EJ-002"));
    expect(calls).toEqual([]);
    expect(screen.getByText("Aún no hay cambios registrados.")).toBeInTheDocument();
  });

  it("no accessibility violations", async () => {
    stubApi();
    const { container } = render(<main>{await page("PRY-2026-001")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
