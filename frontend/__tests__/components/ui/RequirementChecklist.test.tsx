import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { RequirementChecklist } from "@/components/ui/RequirementChecklist";

/**
 * RequirementChecklist (design system «Noche», PromoteChecklist): the exit-deliverable requirements with
 * the count as the title and a progress bar. Each item keeps its state in words («Cumplido» / «Falta»),
 * so it never depends on colour, and a pending item is not styled as an error.
 */
const ITEMS = [
  { label: "Necesidades", met: true },
  { label: "Programa", met: false },
  { label: "Plazo", met: false },
  { label: "Aprobación del cliente registrada", met: true },
];

describe("RequirementChecklist", () => {
  it("titles the list with how many are missing out of the total", () => {
    render(<RequirementChecklist items={ITEMS} target="3 · Anteproyecto" />);
    expect(screen.getByText("Faltan 2 de 4 requisitos para promover a 3 · Anteproyecto")).toBeInTheDocument();
  });

  it("uses the singular when one is missing and a done title when none is", () => {
    const { rerender } = render(
      <RequirementChecklist items={[{ label: "Plazo", met: false }, { label: "Programa", met: true }]} target="3 · Anteproyecto" />,
    );
    expect(screen.getByText("Falta 1 de 2 requisitos para promover a 3 · Anteproyecto")).toBeInTheDocument();
    rerender(<RequirementChecklist items={[{ label: "Plazo", met: true }]} target="3 · Anteproyecto" />);
    expect(screen.getByText("Todos los requisitos cumplidos para promover a 3 · Anteproyecto")).toBeInTheDocument();
  });

  it("shows progress as a progressbar with the met count", () => {
    render(<RequirementChecklist items={ITEMS} target="3 · Anteproyecto" />);
    const bar = screen.getByRole("progressbar", { name: "Requisitos cumplidos" });
    expect(bar).toHaveAttribute("aria-valuenow", "2");
    expect(bar).toHaveAttribute("aria-valuemax", "4");
    expect(bar).toHaveAttribute("aria-valuetext", "2 de 4");
  });

  it("lists every requirement with its state in words", () => {
    render(<RequirementChecklist items={ITEMS} target="3 · Anteproyecto" />);
    const list = screen.getByRole("list", { name: "Requisitos" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    expect(items[0]).toHaveTextContent("Necesidades");
    expect(items[0]).toHaveTextContent("Cumplido");
    expect(items[1]).toHaveTextContent("Programa");
    expect(items[1]).toHaveTextContent("Falta");
  });

  it("does not paint pending requirements as errors", () => {
    render(<RequirementChecklist items={ITEMS} target="3 · Anteproyecto" />);
    const pending = within(screen.getByRole("list", { name: "Requisitos" })).getAllByRole("listitem")[1];
    expect(pending.innerHTML).not.toMatch(/text-bad/);
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<RequirementChecklist items={ITEMS} target="3 · Anteproyecto" />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
