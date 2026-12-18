import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { LoadingState } from "@/components/ui/LoadingState";

/**
 * LoadingState (design system «Noche», composition rule «Loading has a shape»): a polite status with
 * the label for screen readers and skeleton blocks shaped like the content that is coming, instead of
 * a lone line of text.
 */
describe("LoadingState", () => {
  it("announces the label as a polite status", () => {
    render(<LoadingState label="Cargando la cartera…" />);
    const status = screen.getByRole("status", { name: "Cargando la cartera…" });
    expect(status).toHaveTextContent("Cargando la cartera…");
  });

  it("draws one skeleton row per requested line, hidden from assistive technology", () => {
    const { container } = render(<LoadingState label="Cargando" lines={4} />);
    const rows = container.querySelectorAll("[data-skeleton='row']");
    expect(rows).toHaveLength(4);
    rows.forEach((row) => expect(row).toHaveAttribute("aria-hidden", "true"));
  });

  it("can draw figure cards above the rows, like a summary", () => {
    const { container } = render(<LoadingState label="Cargando" figures={4} lines={3} />);
    expect(container.querySelectorAll("[data-skeleton='figure']")).toHaveLength(4);
  });

  it("draws no figures by default and three rows", () => {
    const { container } = render(<LoadingState label="Cargando" />);
    expect(container.querySelectorAll("[data-skeleton='figure']")).toHaveLength(0);
    expect(container.querySelectorAll("[data-skeleton='row']")).toHaveLength(3);
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<LoadingState label="Cargando la cartera…" figures={2} />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
