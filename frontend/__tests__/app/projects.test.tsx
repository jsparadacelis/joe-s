import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import ProjectsPage, { dynamic } from "@/app/projects/page";
import ProjectPage from "@/app/projects/[code]/page";
import PhasePage from "@/app/projects/[code]/phase/[phase]/page";
import PlanAndTimingPage from "@/app/projects/[code]/plan-and-timing/page";
import ProjectLayout from "@/app/projects/[code]/layout";
import { stubProjectNotFound } from "../helpers/mock-api";

// RGB-35: phase 3 renders the preliminary package, whose client components use the router (refresh after promoting).
jest.mock("next/navigation", () => ({
  usePathname: () => "/projects",
  useRouter: () => ({ refresh: jest.fn() }),
  redirect: (url: string) => {
    throw new Error(`NEXT_REDIRECT:${url}`);
  },
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

// RGB-13: «NO-EXISTE» is asked to the API now; it answers 404 project_not_found.
let restoreFetch: () => void;
beforeEach(() => {
  restoreFetch = stubProjectNotFound();
});
afterEach(() => restoreFetch());

const phase = (code: string, f: string) =>
  PhasePage({ params: Promise.resolve({ code, phase: f }) });

describe("/projects", () => {
  it("lists the sample projects with a link to their current phase", async () => {
    render(await ProjectsPage());
    expect(screen.getByRole("heading", { level: 1, name: "Proyectos" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PRY-EJ-001/ })).toHaveAttribute("href", "/projects/PRY-EJ-001/phase/3");
    expect(screen.getByRole("link", { name: /PRY-EJ-002/ })).toHaveAttribute("href", "/projects/PRY-EJ-002/phase/0");
    expect(screen.getByRole("link", { name: /PRY-EJ-003/ })).toHaveAttribute("href", "/projects/PRY-EJ-003/phase/6");
    expect(screen.getByRole("link", { name: /PRY-EJ-004/ })).toHaveAttribute("href", "/projects/PRY-EJ-004/phase/2");
    // RGB-11 fix F1: the three projects that the portfolio also links to.
    expect(screen.getByRole("link", { name: /PRY-EJ-005/ })).toHaveAttribute("href", "/projects/PRY-EJ-005/phase/5");
    expect(screen.getByRole("link", { name: /PRY-EJ-006/ })).toHaveAttribute("href", "/projects/PRY-EJ-006/phase/4");
    expect(screen.getByRole("link", { name: /PRY-EJ-007/ })).toHaveAttribute("href", "/projects/PRY-EJ-007/phase/0");
  });

  it("states that they are sample projects", async () => {
    render(await ProjectsPage());
    expect(screen.getAllByText(/\(ejemplo\)/).length).toBeGreaterThanOrEqual(3);
  });

  it("no accessibility violations", async () => {
    const { container } = render(<main>{await ProjectsPage()}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("/projects/[code]", () => {
  it("redirects to the project's current phase", async () => {
    await expect(ProjectPage({ params: Promise.resolve({ code: "PRY-EJ-001" }) })).rejects.toThrow(
      "/projects/PRY-EJ-001/phase/3",
    );
    await expect(ProjectPage({ params: Promise.resolve({ code: "PRY-EJ-002" }) })).rejects.toThrow(
      "/projects/PRY-EJ-002/phase/0",
    );
  });

  it("returns 404 if the project does not exist", async () => {
    await expect(ProjectPage({ params: Promise.resolve({ code: "NO-EXISTE" }) })).rejects.toThrow(
      "NEXT_NOT_FOUND",
    );
  });
});

describe("/projects/[code]/phase/[phase]", () => {
  // RGB-35: phase 3 replaced the generic deliverable form by the preliminary package, so the generic «Guardar» is
  // checked on a sample whose current phase still uses it (PRY-EJ-006, phase 4).
  it("current phase: phase timeline, no notice and editable fields with Guardar", async () => {
    render(await phase("PRY-EJ-006", "4"));
    expect(screen.getByRole("navigation", { name: "Fases del proyecto" })).toBeInTheDocument();
    expect(screen.getAllByRole("link").find((l) => l.getAttribute("aria-current") === "page")).toHaveAttribute(
      "href",
      "/projects/PRY-EJ-006/phase/4",
    );
    expect(screen.queryByText(/Fase cerrada/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Vista previa/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Guardar" })).toBeInTheDocument();
    const fields = screen.getAllByRole("textbox");
    expect(fields.length).toBeGreaterThan(0);
    for (const c of fields) expect(c).toBeEnabled();
  });

  it("previous phase: read-only, closed-phase notice and back to the current one", async () => {
    render(await phase("PRY-EJ-001", "1"));
    expect(screen.getByText(/Fase cerrada · versión congelada/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Volver a la fase actual" })).toHaveAttribute(
      "href",
      "/projects/PRY-EJ-001/phase/3",
    );
    expect(screen.queryByRole("button", { name: "Guardar" })).not.toBeInTheDocument();
    const fields = screen.getAllByRole("textbox") as HTMLInputElement[];
    expect(fields.length).toBeGreaterThan(0);
    for (const c of fields) expect(c.readOnly || c.disabled).toBe(true);
    const nav = screen.getByRole("navigation", { name: "Fases del proyecto" });
    expect(within(nav).getAllByRole("link").filter((l) => l.hasAttribute("aria-current"))).toHaveLength(1);
  });

  it("next phase: preview, notice and everything disabled", async () => {
    render(await phase("PRY-EJ-001", "5"));
    expect(screen.getByText("Vista previa: nada se guarda en esta fase")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Volver a la fase actual" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar" })).not.toBeInTheDocument();
    for (const c of screen.getAllByRole("textbox")) expect(c).toBeDisabled();
  });

  it("shows a single level-1 heading", async () => {
    render(await phase("PRY-EJ-003", "6"));
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it.each(["8", "-1", "01", "abc", ""])("invalid phase %j returns 404", async (f) => {
    await expect(phase("PRY-EJ-001", f)).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("nonexistent project returns 404", async () => {
    await expect(phase("NO-EXISTE", "0")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("no accessibility violations in read-only and preview modes", async () => {
    for (const f of ["1", "5", "3"]) {
      const { container, unmount } = render(<main>{await phase("PRY-EJ-001", f)}</main>);
      expect(await axe(container)).toHaveNoViolations();
      unmount();
    }
  });
});

// RGB-11 fix F1: every portfolio link (/projects/{code}/phase/{current phase}) must resolve, never 404.
describe("portfolio links resolve to the project's current phase", () => {
  it.each([
    ["PRY-EJ-005", "5"],
    ["PRY-EJ-006", "4"],
    ["PRY-EJ-007", "0"],
  ])("%s phase %s renders with a single h1", async (code, f) => {
    render(await phase(code, f));
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("navigation", { name: "Fases del proyecto" })).toBeInTheDocument();
  });

  it.each(["PRY-EJ-005", "PRY-EJ-006", "PRY-EJ-007"])("/projects/%s redirects to its current phase", async (code) => {
    const target = { "PRY-EJ-005": 5, "PRY-EJ-006": 4, "PRY-EJ-007": 0 }[code];
    await expect(ProjectPage({ params: Promise.resolve({ code }) })).rejects.toThrow(
      `/projects/${code}/phase/${target}`,
    );
  });

  // RGB-13: sample fixtures replace the former sample fetchPortfolio; real codes are covered in the RGB-13 block below.
  it("every sample portfolio row resolves on its row's phase page", async () => {
    const { SAMPLE_ROWS } = await import("../helpers/portfolio-sample");
    for (const row of SAMPLE_ROWS) {
      const { unmount } = render(await phase(row.code, String(row.phase)));
      unmount();
    }
  });

  it.each([
    ["PRY-EJ-005", "5"],
    ["PRY-EJ-006", "4"],
    ["PRY-EJ-007", "0"],
  ])("%s phase %s: no accessibility violations", async (code, f) => {
    const { container } = render(<main>{await phase(code, f)}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("/projects/[code]/phase/2 · technical data (RGB-29)", () => {
  const TITLE = "Datos técnicos del inmueble";

  it("PRY-EJ-004 (current phase): panel with the prefilled reference and «Obtener datos técnicos»", async () => {
    render(await phase("PRY-EJ-004", "2"));
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(screen.getByLabelText(/Referencia catastral/)).toHaveValue("1234567DG3413S0001AB");
    expect(screen.getByRole("button", { name: "Obtener datos técnicos" })).toBeEnabled();
    expect(screen.queryByRole("heading", { name: "Parcela" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("PRY-EJ-004 still shows the generic deliverable, with «Guardar»", async () => {
    render(await phase("PRY-EJ-004", "2"));
    expect(screen.getByRole("button", { name: "Guardar" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
  });

  it("PRY-EJ-001 (done phase): read-only, with saved data visible and disabled", async () => {
    render(await phase("PRY-EJ-001", "2"));
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Parcela" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Capacidad" })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Dirección/)).toBeDisabled();
    expect(screen.getByLabelText(/^Dirección/)).not.toHaveValue("");
    expect(screen.getByLabelText(/^Zona climática/)).toBeDisabled();
    expect(screen.getByLabelText(/^Edificabilidad/)).toBeDisabled();
    expect(screen.getAllByRole("checkbox")).toHaveLength(26);
    for (const c of screen.getAllByRole("checkbox")) expect(c).toBeDisabled();
    expect(screen.getByText("Todo verificado")).toBeInTheDocument();
    expect(screen.getByText("2 editados")).toBeInTheDocument();
    for (const name of [/Obtener datos técnicos/, /Volver a consultar/, /Marcar todo como verificado/]) {
      const b = screen.queryByRole("button", { name: name });
      if (b) expect(b).toBeDisabled();
    }
  });

  it("PRY-EJ-002 (next phase): preview with the query disabled", async () => {
    render(await phase("PRY-EJ-002", "2"));
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    // The plan does not fix whether, without data, the preview shows the input or a notice: both are fine, but never queryable.
    const b = screen.queryByRole("button", { name: /Obtener datos técnicos/ });
    if (b) expect(b).toBeDisabled();
    else expect(screen.getByText("Sin datos técnicos registrados.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Parcela" })).not.toBeInTheDocument();
  });

  it.each([
    ["PRY-EJ-001", "3"],
    ["PRY-EJ-001", "1"],
    ["PRY-EJ-004", "3"],
    ["PRY-EJ-004", "1"],
    ["PRY-EJ-003", "6"],
  ])("%s phase %s: does not show the technical data panel", async (code, f) => {
    render(await phase(code, f));
    expect(screen.queryByRole("heading", { name: TITLE })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Obtener datos técnicos/ })).not.toBeInTheDocument();
  });

  it.each([
    ["PRY-EJ-004", "2"],
    ["PRY-EJ-001", "2"],
    ["PRY-EJ-002", "2"],
  ])("%s phase %s: no accessibility violations", async (code, f) => {
    const { container } = render(<main>{await phase(code, f)}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("/projects/[code]/phase/3 · 3D relief viewer (RGB-34)", () => {
  const TITLE = "Relieve 3D del terreno";

  // RGB-35: the deliverable of phase 3 is now the preliminary package (no generic panel); the viewer stays below it.
  it("PRY-EJ-001 (current phase): panel with the sheet's reference, below the preliminary package", async () => {
    render(await phase("PRY-EJ-001", "3"));
    const panel = screen.getByRole("heading", { name: TITLE });
    expect(panel).toBeInTheDocument();
    expect(screen.getByLabelText("Referencia catastral")).toHaveValue("1234567DG3413S0001AB");
    expect(screen.getByRole("button", { name: "Ver relieve" })).toBeEnabled();
    expect(screen.queryByRole("heading", { name: /^Entregable/ })).not.toBeInTheDocument();
    const deliverable = screen.getByRole("heading", { level: 2, name: "Paquete de anteproyecto" });
    expect(deliverable.compareDocumentPosition(panel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it.each([
    ["PRY-EJ-002", "preview (current phase 0)"],
    ["PRY-EJ-004", "preview (current phase 2)"],
    ["PRY-EJ-003", "read-only (current phase 6)"],
  ])("%s phase 3, %s: the viewer is also available (it is a query, saves nothing)", async (code) => {
    render(await phase(code, "3"));
    expect(screen.getByRole("heading", { name: TITLE })).toBeInTheDocument();
    expect(screen.getByLabelText("Referencia catastral")).toBeEnabled();
    expect(screen.getByRole("button", { name: "Ver relieve" })).toBeEnabled();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("PRY-EJ-002 phase 3: no reference on the sheet, the viewer's guide message", async () => {
    render(await phase("PRY-EJ-002", "3"));
    expect(screen.getByLabelText("Referencia catastral")).toHaveValue("");
    expect(
      screen.getByText("Escribe una referencia catastral de 20 caracteres y pulsa «Ver relieve»."),
    ).toBeInTheDocument();
  });

  it.each([
    ["PRY-EJ-001", "0"],
    ["PRY-EJ-001", "1"],
    ["PRY-EJ-001", "2"],
    ["PRY-EJ-001", "4"],
    ["PRY-EJ-001", "5"],
    ["PRY-EJ-001", "6"],
    ["PRY-EJ-001", "7"],
    ["PRY-EJ-004", "2"],
    ["PRY-EJ-003", "6"],
  ])("%s phase %s: does not show the relief viewer", async (code, f) => {
    render(await phase(code, f));
    expect(screen.queryByRole("heading", { name: TITLE })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ver relieve" })).not.toBeInTheDocument();
  });

  it.each([
    ["PRY-EJ-001", "3"],
    ["PRY-EJ-002", "3"],
    ["PRY-EJ-003", "3"],
  ])("%s phase %s: no accessibility violations", async (code, f) => {
    const { container } = render(<main>{await phase(code, f)}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});

// RGB-13: a project created through the API (code PRY-AAAA-NNN) opens without a 404; the PRY-EJ samples keep working.
describe("a real project created through the API (RGB-13)", () => {
  const originalFetch = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  function mockProjects(known: Record<string, unknown>) {
    const fetchMock = jest.fn(async (url: string) => {
      const code = decodeURIComponent(url.split("/api/projects/")[1] ?? "");
      if (code in known) return { ok: true, status: 200, text: async () => JSON.stringify(known[code]) };
      return {
        ok: false,
        status: 404,
        text: async () => JSON.stringify({ detail: { code: "project_not_found", message: `No existe el proyecto ${code}.` } }),
      };
    });
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    return fetchMock;
  }
  const real = { "PRY-2026-001": { code: "PRY-2026-001", name: "Test opportunity", current_phase: 0 } };

  it("its phase page renders with the name, the code and a single h1", async () => {
    mockProjects(real);
    render(await phase("PRY-2026-001", "0"));
    expect(screen.getByRole("heading", { level: 1, name: "Test opportunity" })).toBeInTheDocument();
    expect(screen.getByText(/PRY-2026-001 · Fase 0/)).toBeInTheDocument();
  });

  it("/projects/{code} redirects to phase 0", async () => {
    mockProjects(real);
    await expect(ProjectPage({ params: Promise.resolve({ code: "PRY-2026-001" }) })).rejects.toThrow(
      "/projects/PRY-2026-001/phase/0",
    );
  });

  it("its layout shows the project sections (tabs)", async () => {
    mockProjects(real);
    render(await ProjectLayout({ params: Promise.resolve({ code: "PRY-2026-001" }), children: <p>contenido</p> }));
    expect(screen.getByRole("navigation", { name: "Secciones del proyecto" })).toBeInTheDocument();
  });

  it("«Plan y tiempos» says «Sin plan hasta promover» (no sample plan is invented)", async () => {
    mockProjects(real);
    render(await PlanAndTimingPage({ params: Promise.resolve({ code: "PRY-2026-001" }) }));
    expect(screen.getByText("Sin plan hasta promover")).toBeInTheDocument();
  });

  it("a code that exists nowhere is a 404", async () => {
    mockProjects(real);
    await expect(phase("PRY-2026-999", "0")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("no accessibility violations on the phase page", async () => {
    mockProjects(real);
    const { container } = render(<main>{await phase("PRY-2026-001", "0")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });

  // RGB-18 production review: «La de la ficha» takes the reference of the real sheet (live or frozen v1).
  describe("phase 3 relief of a real project", () => {
    const REFERENCE = "1234567DG3413S0001AB";
    const project = { code: "PRY-2026-003", name: "Test house", current_phase: 3 };
    const sheet = (value: string | null) => ({
      code: "PRY-2026-003",
      phase: 3,
      frozen_version: 1,
      permissions: { can_edit: false, can_promote: false },
      completion: { filled: 1, required: 1, percent: 100 },
      blocks: [
        {
          block: "identification",
          filled: 1,
          required: 1,
          complete: true,
          fields: [{ field: "cadastral_reference", required: true, value, source: "manual" }],
        },
      ],
    });
    function stub(sheetReply: { status: number; body: unknown }) {
      const fetchMock = jest.fn(async (url: string) => {
        const { status, body } = url.endsWith("/sheet") ? sheetReply : { status: 200, body: project };
        return { ok: status < 300, status, text: async () => JSON.stringify(body) };
      });
      globalThis.fetch = fetchMock as unknown as typeof fetch;
      return fetchMock;
    }

    it("the sheet's reference fills the viewer and enables «La de la ficha»", async () => {
      const fetchMock = stub({ status: 200, body: sheet(REFERENCE) });
      render(await phase("PRY-2026-003", "3"));
      expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/\/api\/projects\/PRY-2026-003\/sheet$/), expect.anything());
      expect(screen.getByLabelText("Referencia catastral")).toHaveValue(REFERENCE);
      expect(screen.getByRole("button", { name: "La de la ficha" })).toBeEnabled();
    });

    it("no sheet yet (404 sheet_not_found): the shortcut is disabled and says why, no error", async () => {
      stub({ status: 404, body: { detail: { code: "sheet_not_found", message: "El proyecto aún no tiene ficha." } } });
      render(await phase("PRY-2026-003", "3"));
      expect(screen.getByRole("button", { name: "La de la ficha" })).toHaveAccessibleDescription("La ficha no tiene referencia catastral.");
      expect(screen.queryByText(/No se pudo cargar la referencia catastral/)).not.toBeInTheDocument();
    });

    it("an API failure is reported and the rest of the page stays", async () => {
      stub({ status: 500, body: { detail: { code: "boom", message: "El servidor falló." } } });
      const { container } = render(<main>{await phase("PRY-2026-003", "3")}</main>);
      expect(screen.getByText(/No se pudo cargar la referencia catastral de la ficha\. El servidor falló\./)).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Relieve 3D del terreno" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "La de la ficha" })).toBeDisabled();
      expect(await axe(container)).toHaveNoViolations();
    });
  });

  it("the PRY-EJ samples do not touch the network", async () => {
    const fetchMock = mockProjects({});
    render(await phase("PRY-EJ-001", "3"));
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("/projects is rendered per request (RGB-13)", () => {
  it("is dynamic: the list of real projects must not be frozen at build time", () => {
    expect(dynamic).toBe("force-dynamic");
  });

  it("the panel is no longer called «de ejemplo» (real and sample projects share the list) and says which are fictitious", async () => {
    render(await ProjectsPage());
    expect(screen.queryByRole("heading", { name: "Proyectos de ejemplo" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Proyectos" })).toBeInTheDocument();
    expect(screen.getByText(/PRY-EJ-NNN.*ficticios/)).toBeInTheDocument();
  });
});
