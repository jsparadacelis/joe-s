import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { Button } from "@/components/ui/Button";

describe("Button", () => {
  it("is type=button by default", () => {
    render(<Button>Guardar</Button>);
    expect(screen.getByRole("button", { name: "Guardar" })).toHaveAttribute("type", "button");
  });

  it("fires onClick and does not when disabled", async () => {
    const onClick = jest.fn();
    const { rerender } = render(<Button onClick={onClick}>Ir</Button>);
    await userEvent.click(screen.getByRole("button"));
    expect(onClick).toHaveBeenCalledTimes(1);
    rerender(<Button onClick={onClick} disabled>Ir</Button>);
    await userEvent.click(screen.getByRole("button"));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("applies variants through tokens", () => {
    render(<Button variant="point" size="sm">Acento</Button>);
    expect(screen.getByRole("button")).toHaveClass("bg-point", "text-on-point");
  });

  it("fills the primary button with the point accent", () => {
    render(<Button variant="primary">Promover a fase 4</Button>);
    expect(screen.getByRole("button")).toHaveClass("bg-point", "text-on-point", "border-point", "font-extrabold");
  });

  it("gives the default button a control border that meets 3:1", () => {
    render(<Button>Guardar ficha</Button>);
    expect(screen.getByRole("button")).toHaveClass("bg-surface", "border-control");
    expect(screen.getByRole("button")).not.toHaveClass("border-hair");
  });

  it("uses the control height for md and a smaller one for sm", () => {
    const { rerender } = render(<Button>Ir</Button>);
    expect(screen.getByRole("button")).toHaveClass("min-h-control");
    rerender(<Button size="sm">Ir</Button>);
    expect(screen.getByRole("button")).toHaveClass("min-h-8");
  });

  it("keeps disabled buttons readable instead of fading them", () => {
    render(<Button variant="primary" disabled>Promover a fase 2</Button>);
    const button = screen.getByRole("button");
    expect(button).toHaveClass("disabled:bg-surface-2", "disabled:text-muted", "disabled:border-hair");
    expect(button.className).not.toMatch(/disabled:opacity-45/);
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<Button>Aceptar</Button>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
