/** RGB-44 · «Descargar PDF» in the phase page: next to a real sheet, never in phase 0 nor in the PRY-EJ samples. */
import { act, render, screen, within } from "@testing-library/react";
import PhasePage from "@/app/projects/[code]/phase/[phase]/page";
import { API_SHEET } from "../helpers/sheet-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/phase/1",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

const reply = (status: number, body: unknown) => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const original = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = original;
});

async function open(code: string, viewed: string, currentPhase: number, role = "partner") {
  globalThis.fetch = (async (url: string) => {
    const u = String(url);
    if (u.endsWith("/api/me")) return reply(200, { role, qualifications: [] });
    if (u.endsWith("/sheet")) return reply(200, API_SHEET);
    if (u.endsWith("/scoring") || u.endsWith("/plan")) return reply(404, { detail: { code: "not_found", message: "No hay." } });
    return reply(200, { code, name: "Test house", current_phase: currentPhase, project_type: "single_family_house" });
  }) as unknown as typeof fetch;
  const view = render(await PhasePage({ params: Promise.resolve({ code, phase: viewed }) }));
  await act(async () => undefined);
  return view;
}
const pdfButton = () => screen.queryByRole("button", { name: "Descargar PDF" });

describe("PDF button in the phase page (RGB-44)", () => {
  it.each([1, 4])("is inside the sheet panel with the project in phase %s", async (currentPhase) => {
    await open("PRY-2026-001", "1", currentPhase);
    const panel = screen.getByRole("heading", { name: "Ficha del proyecto" }).closest("section");
    expect(within(panel as HTMLElement).getByRole("button", { name: "Descargar PDF" })).toBeEnabled();
  });

  it("is not shown to an architect", async () => {
    await open("PRY-2026-001", "1", 1, "architect");
    expect(screen.getByRole("heading", { name: "Ficha del proyecto" })).toBeInTheDocument();
    expect(pdfButton()).toBeNull();
  });

  it.each(["0", "1"])("is not shown for a project in phase 0 (viewing phase %s), even if a sheet came back", async (viewed) => {
    await open("PRY-2026-001", viewed, 0);
    expect(pdfButton()).toBeNull();
  });

  it.each(["PRY-EJ-001", "PRY-EJ-002"])("is not shown for the sample %s", async (code) => {
    await open(code, "1", 1);
    expect(pdfButton()).toBeNull();
  });
});
