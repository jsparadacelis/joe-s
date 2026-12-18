/**
 * RGB-17a contract of `@/components/project/sheet/ProjectSheet` (to be created by the front developer):
 *   <ProjectSheet sheet={ProjectSheet} />   (type from `@/lib/sheet`)
 * An <h2> «Ficha del proyecto»; one <SheetBlock> per block, in the order received. RGB-17 review: the
 * completion summary (percentage and missing fields) is owned by <PromotePanel> only, so it is shown
 * once; this component no longer repeats it.
 */
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: jest.fn() }) }));

import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { ProjectSheet } from "@/components/project/sheet/ProjectSheet";
import type { ProjectSheet as ProjectSheetModel } from "@/lib/sheet";
import { API_SHEET } from "../../../helpers/sheet-fixtures";

const SHEET = API_SHEET as unknown as ProjectSheetModel;
const COMPLETE = {
  ...API_SHEET,
  completion: { filled: 20, required: 20, percent: 100 },
  blocks: API_SHEET.blocks.map((b) => ({
    ...b,
    filled: b.required,
    complete: true,
    fields: b.fields.map((f) => (f.required && f.value === null ? { ...f, value: "Dato de prueba" } : f)),
  })),
} as unknown as ProjectSheetModel;

describe("<ProjectSheet>", () => {
  it("has an h2 «Ficha del proyecto» and the eight blocks as h3 in order", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(screen.getByRole("heading", { level: 2, name: "Ficha del proyecto" })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Identificación", "Encargo", "Gobierno", "Cliente", "Tiempo", "Riesgo", "Información", "Estado",
    ]);
  });

  it("shows the completion summary once, inside the promotion panel", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(screen.getAllByText(/Faltan por rellenar/)).toHaveLength(1);
    const panel = within(screen.getByRole("region", { name: "Promoción a Briefing" }));
    expect(panel.getByText(/35 %/)).toBeInTheDocument();
    expect(panel.getByText(/7 de 20 campos obligatorios/)).toBeInTheDocument();
    expect(panel.getByText("Identificación", { selector: "strong" })).toBeInTheDocument();
    expect(panel.getByText("Gobierno", { selector: "strong" })).toBeInTheDocument();
    for (const filledOrOptional of ["Nombre", "Equipo", "Plan confirmado", "Semáforo"]) {
      expect(panel.queryByText(filledOrOptional)).not.toBeInTheDocument();
    }
  });

  it("each block says «Completo» or «Faltan N»", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(within(screen.getByRole("region", { name: "Estado" })).getByText("Completo")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Gobierno" })).getByText("Faltan 3")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Encargo" })).getByText("Faltan 3")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Tiempo" })).getByText("Faltan 2")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Identificación" })).getByText("Falta 1")).toBeInTheDocument();
  });

  it("marks the required empty fields with text: one mark per missing field of the whole sheet", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(screen.getAllByText("Obligatorio · falta")).toHaveLength(20 - 7);
  });

  it("labels the preloaded fields «del scoring» (the confirmed plan included)", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(screen.getAllByText(/del scoring/i)).toHaveLength(5);
  });

  it("shows the enumerated values in Spanish and the confirmed plan total", () => {
    render(<ProjectSheet sheet={SHEET} />);
    expect(screen.getByText("Vivienda unifamiliar")).toBeInTheDocument();
    expect(screen.getByText("Media")).toBeInTheDocument();
    expect(screen.getByText("En plazo")).toBeInTheDocument();
    expect(screen.getByText(/65 semanas/)).toBeInTheDocument();
    for (const raw of ["single_family_house", "medium", "green"]) expect(screen.queryByText(raw)).not.toBeInTheDocument();
  });

  it("an empty completion shows 0 % in the single summary", () => {
    const empty = { ...SHEET, completion: { filled: 0, required: 20, percent: 0 } };
    render(<ProjectSheet sheet={empty} />);
    const panel = within(screen.getByRole("region", { name: "Promoción a Briefing" }));
    expect(panel.getByText(/0 %/)).toBeInTheDocument();
    expect(panel.getByText(/0 de 20 campos obligatorios/)).toBeInTheDocument();
  });

  it("a complete sheet has no missing marks and every block says «Completo»", () => {
    render(<ProjectSheet sheet={COMPLETE} />);
    expect(screen.queryByText("Obligatorio · falta")).not.toBeInTheDocument();
    expect(screen.getAllByText("Completo")).toHaveLength(8);
    expect(screen.queryByText(/Faltan?\s\d/)).not.toBeInTheDocument();
    expect(screen.getByText(/100 %/)).toBeInTheDocument();
  });

  it("no accessibility violations (incomplete and complete)", async () => {
    const first = render(<ProjectSheet sheet={SHEET} />);
    expect(await axe(first.container)).toHaveNoViolations();
    first.unmount();
    const second = render(<ProjectSheet sheet={COMPLETE} />);
    expect(await axe(second.container)).toHaveNoViolations();
  });
});
