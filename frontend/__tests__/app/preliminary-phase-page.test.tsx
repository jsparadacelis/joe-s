/**
 * RGB-35 integration of `<PreliminaryScreen>` in `app/projects/[code]/phase/[phase]/page.tsx`:
 *   - Viewed phase 3 replaces the generic «Entregable · Anteproyecto» panel (the generic form and its «Guardar» button
 *     with no effect) by the real package. The 3D relief viewer (RGB-34) stays, below the package.
 *   - A real project asks `GET /api/projects/{code}/preliminary-package` once, on the server. Current phase 3: live
 *     package; current phase > 3: the frozen v1. A 404 `package_not_found` (current phase < 3, a preview) shows
 *     «Todavía no hay paquete de anteproyecto para este proyecto.»; another failure shows «No se pudo cargar el paquete
 *     de anteproyecto.» plus the reason (role="alert"). The rest of the page stays.
 *   - A PRY-EJ sample uses the simulated API: never the network.
 *   - Any other viewed phase keeps its generic panel and never calls the package API (RGB-36 is not implemented here).
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import PhasePage from "@/app/projects/[code]/phase/[phase]/page";
import { API_PACKAGE_COMPLETE, API_PACKAGE_FROZEN, API_PACKAGE_INCOMPLETE, API_PACKAGE_READ_ONLY } from "../helpers/preliminary-fixtures";
import { reply } from "../helpers/technical-data-fake-api";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/phase/3",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const page = (code: string, phase: string) => PhasePage({ params: Promise.resolve({ code, phase }) });
const GENERIC_PANEL = "Entregable · Anteproyecto";
const PACKAGE_HEADING = "Paquete de anteproyecto";
const RELIEF_HEADING = "Relieve 3D del terreno";

function stubApi({ currentPhase = 3, packageReply = reply(200, API_PACKAGE_COMPLETE) }: { currentPhase?: number; packageReply?: ReturnType<typeof reply> } = {}) {
  const calls: { url: string; method: string }[] = [];
  const original = globalThis.fetch;
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET" });
    if (u.endsWith("/preliminary-package")) return packageReply;
    if (u.endsWith("/sheet")) return reply(404, { detail: { code: "sheet_not_found", message: "El proyecto aún no tiene ficha." } });
    if (u.endsWith("/brief")) return reply(404, { detail: { code: "brief_not_found", message: "Sin brief." } });
    if (u.endsWith("/technical-data")) return reply(404, { detail: { code: "not_found", message: "Sin datos." } });
    if (u.endsWith("/scoring")) return reply(404, { detail: { code: "scoring_not_found", message: "Sin scoring." } });
    if (u.endsWith("/plan")) return reply(404, { detail: { code: "plan_not_found", message: "Sin plan." } });
    return reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: currentPhase, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
  return {
    calls,
    packageCalls: () => calls.filter((c) => c.url.includes("/preliminary-package")),
    restore: () => (globalThis.fetch = original),
  };
}

let restore: () => void = () => undefined;
afterEach(() => restore());

describe("preliminary package in the phase 3 page (RGB-35)", () => {
  it("phase 3 of a real project: asks the package once and shows it instead of the generic deliverable panel", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(stub.packageCalls()).toEqual([{ url: expect.stringMatching(/\/api\/projects\/PRY-2026-001\/preliminary-package$/), method: "GET" }]);
    expect(screen.getByRole("heading", { level: 2, name: PACKAGE_HEADING })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: PACKAGE_HEADING })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Promoción a Proyecto básico" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: GENERIC_PANEL })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar" })).not.toBeInTheDocument();
  });

  it("the relief viewer stays, below the package", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    const packageHeading = screen.getByRole("heading", { level: 2, name: PACKAGE_HEADING });
    const relief = screen.getByRole("heading", { name: RELIEF_HEADING });
    expect(packageHeading.compareDocumentPosition(relief) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("the server's permissions decide: can_edit false shows the values read-only", async () => {
    const stub = stubApi({ packageReply: reply(200, API_PACKAGE_READ_ONLY) });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(screen.queryByRole("form", { name: PACKAGE_HEADING })).not.toBeInTheDocument();
    expect(screen.getByText("Rehabilitación integral")).toBeInTheDocument();
  });

  it("an incomplete package: the promote button is disabled with its reason", async () => {
    const stub = stubApi({ packageReply: reply(200, API_PACKAGE_INCOMPLETE) });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(screen.getByRole("button", { name: "Promover a 4 · Proyecto básico" })).toBeDisabled();
    expect(screen.getByText("Faltan 2 requisitos")).toBeInTheDocument();
  });

  it.each([4, 7])("current phase %s: shows the frozen v1 read-only, and still no generic panel", async (current) => {
    const stub = stubApi({ currentPhase: current, packageReply: reply(200, API_PACKAGE_FROZEN) });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(screen.getByText("Paquete de anteproyecto v1 congelado · solo lectura")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Promover/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar paquete" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: GENERIC_PANEL })).not.toBeInTheDocument();
  });

  it("404 package_not_found (a preview before phase 3): a clear message, no generic panel, the page stays", async () => {
    const stub = stubApi({
      currentPhase: 2,
      packageReply: reply(404, { detail: { code: "package_not_found", message: "El proyecto aún no tiene paquete de anteproyecto." } }),
    });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(screen.getByText("Todavía no hay paquete de anteproyecto para este proyecto.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: PACKAGE_HEADING })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: GENERIC_PANEL })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: RELIEF_HEADING })).toBeInTheDocument();
  });

  it("an API failure shows «No se pudo cargar el paquete de anteproyecto.» plus the reason, and the page stays", async () => {
    const stub = stubApi({ packageReply: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudo cargar el paquete de anteproyecto.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("a response that is not a package is reported like any other failure", async () => {
    const stub = stubApi({ packageReply: reply(200, { hello: "world" }) });
    restore = stub.restore;
    render(await page("PRY-2026-001", "3"));
    expect(screen.getByRole("alert")).toHaveTextContent("La respuesta del paquete de anteproyecto no es válida. Inténtalo de nuevo.");
  });

  it.each(["0", "1", "2", "4", "5"])("phase %s of a real project: no package, no call, its generic panel stays", async (viewed) => {
    const stub = stubApi({ currentPhase: 4 });
    restore = stub.restore;
    render(await page("PRY-2026-001", viewed));
    expect(screen.queryByRole("heading", { level: 2, name: PACKAGE_HEADING })).not.toBeInTheDocument();
    expect(stub.packageCalls()).toEqual([]);
    if (viewed === "4") expect(screen.getByRole("heading", { name: "Entregable · Proyecto básico" })).toBeInTheDocument();
  });
});

describe("preliminary package of the PRY-EJ samples (simulated API)", () => {
  it("PRY-EJ-001 (current phase 3): the editable package from the simulated API, without the network", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-EJ-001", "3"));
    expect(screen.getByRole("heading", { level: 2, name: PACKAGE_HEADING })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: PACKAGE_HEADING })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Requisitos" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: GENERIC_PANEL })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: RELIEF_HEADING })).toBeInTheDocument();
    expect(stub.calls).toEqual([]);
  });

  it("PRY-EJ-006 (current phase 4): the frozen v1, without the network", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-EJ-006", "3"));
    expect(screen.getByText("Paquete de anteproyecto v1 congelado · solo lectura")).toBeInTheDocument();
    expect(stub.calls).toEqual([]);
  });

  it("PRY-EJ-004 (current phase 2): the preview says there is no package yet", async () => {
    const stub = stubApi();
    restore = stub.restore;
    render(await page("PRY-EJ-004", "3"));
    expect(screen.getByText("Todavía no hay paquete de anteproyecto para este proyecto.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: GENERIC_PANEL })).not.toBeInTheDocument();
    expect(stub.packageCalls()).toEqual([]);
  });
});

describe("accessibility of the phase 3 page", () => {
  it("no violations: editable, frozen, empty and sample", async () => {
    const live = stubApi();
    restore = live.restore;
    const first = render(<main>{await page("PRY-2026-001", "3")}</main>);
    expect(await axe(first.container)).toHaveNoViolations();
    first.unmount();
    live.restore();
    const frozen = stubApi({ currentPhase: 4, packageReply: reply(200, API_PACKAGE_FROZEN) });
    restore = frozen.restore;
    const second = render(<main>{await page("PRY-2026-001", "3")}</main>);
    expect(await axe(second.container)).toHaveNoViolations();
    second.unmount();
    frozen.restore();
    const empty = stubApi({
      currentPhase: 2,
      packageReply: reply(404, { detail: { code: "package_not_found", message: "Sin paquete." } }),
    });
    restore = empty.restore;
    const third = render(<main>{await page("PRY-2026-001", "3")}</main>);
    expect(await axe(third.container)).toHaveNoViolations();
    third.unmount();
    const fourth = render(<main>{await page("PRY-EJ-001", "3")}</main>);
    expect(await axe(fourth.container)).toHaveNoViolations();
  });
});
