import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { FrozenStartSummary } from "@/components/scoring/FrozenStartSummary";
import type { ConfirmedPlan } from "@/lib/start";

/**
 * Design system «Noche», composition rule «Width follows content»: the baseline plan is a two-column
 * label–value table, so it is capped in width and the weeks sit right-aligned next to their phase,
 * instead of stretching across the panel.
 */
const PLAN = {
  weeksByPhase: [2, 3, 5, 6, 8, 36, 4],
  total: 64,
  confirmedAt: "2026-12-01T10:00:00Z",
  confirmedBy: "test-user",
} as unknown as ConfirmedPlan;

describe("FrozenStartSummary plan table", () => {
  it("caps the plan table to a narrow width", () => {
    render(<FrozenStartSummary scoring={null} plan={PLAN} />);
    const table = screen.getByRole("table", { name: "Plan de la línea base" });
    expect(table.parentElement).toHaveClass("max-w-md");
  });

  it("right-aligns the weeks next to each phase", () => {
    render(<FrozenStartSummary scoring={null} plan={PLAN} />);
    expect(screen.getByRole("columnheader", { name: "Semanas" })).toHaveClass("text-right");
    expect(screen.getByRole("cell", { name: "36" })).toHaveClass("text-right");
  });

  it("shows the total under the table", () => {
    render(<FrozenStartSummary scoring={null} plan={PLAN} />);
    expect(screen.getByText("Total: 64 semanas")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<FrozenStartSummary scoring={null} plan={PLAN} />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
