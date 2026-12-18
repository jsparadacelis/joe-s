/**
 * RGB-48 review fix 4 · below `md` the sidebar folds away and the header offers a «Menú» button.
 *   The sidebar (<aside> holding nav «Principal») has an id and the classes `hidden md:flex` while closed,
 *   so desktop does not change. The header has a button «Menú» (`md:hidden`, aria-expanded, aria-controls = sidebar id).
 *   Opening it shows the sidebar as a fixed panel; Escape, the button again or a route change close it.
 *   Escape returns focus to «Menú».
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { AppShell } from "@/components/layout/AppShell";

const mockPathname = jest.fn(() => "/portfolio");
jest.mock("next/navigation", () => ({ usePathname: () => mockPathname() }));

// Keep the header (GET /api/me) and the sidebar badge off the network: every API call stays pending.
jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  request: jest.fn(() => new Promise(() => undefined)),
}));

const sidebar = () => screen.getByRole("navigation", { name: "Principal" }).closest("aside") as HTMLElement;
const menuButton = () => within(screen.getByRole("banner")).getByRole("button", { name: "Menú" });

beforeEach(() => mockPathname.mockReturnValue("/portfolio"));

describe("AppShell · small screens", () => {
  it("folds the sidebar below md and keeps it on desktop", () => {
    render(<AppShell><p>Contenido</p></AppShell>);
    expect(sidebar()).not.toBeNull();
    expect(sidebar()).toHaveClass("hidden", "md:flex");
  });

  it("offers a «Menú» button in the header, only below md, that controls the sidebar", () => {
    render(<AppShell><p>Contenido</p></AppShell>);
    const button = menuButton();
    expect(button).toHaveClass("md:hidden");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(sidebar().id).not.toBe("");
    expect(button).toHaveAttribute("aria-controls", sidebar().id);
  });

  it("opens the sidebar as a fixed panel and closes it again with the button", async () => {
    const user = userEvent.setup();
    render(<AppShell><p>Contenido</p></AppShell>);
    await user.click(menuButton());
    expect(menuButton()).toHaveAttribute("aria-expanded", "true");
    expect(sidebar()).not.toHaveClass("hidden");
    expect(sidebar()).toHaveClass("fixed");
    await user.click(menuButton());
    expect(menuButton()).toHaveAttribute("aria-expanded", "false");
    expect(sidebar()).toHaveClass("hidden");
  });

  it("Escape closes the open menu and returns focus to «Menú»", async () => {
    const user = userEvent.setup();
    render(<AppShell><p>Contenido</p></AppShell>);
    await user.click(menuButton());
    within(sidebar()).getAllByRole("link")[0].focus();
    await user.keyboard("{Escape}");
    expect(menuButton()).toHaveAttribute("aria-expanded", "false");
    expect(sidebar()).toHaveClass("hidden");
    expect(menuButton()).toHaveFocus();
  });

  it("closes the menu when the page changes", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<AppShell><p>Contenido</p></AppShell>);
    await user.click(menuButton());
    expect(menuButton()).toHaveAttribute("aria-expanded", "true");
    mockPathname.mockReturnValue("/to-promote");
    rerender(<AppShell><p>Otra página</p></AppShell>);
    expect(menuButton()).toHaveAttribute("aria-expanded", "false");
    expect(sidebar()).toHaveClass("hidden");
  });

  it("has no axe violations with the menu open", async () => {
    const user = userEvent.setup();
    const { container } = render(<AppShell><h1>Título</h1></AppShell>);
    await user.click(menuButton());
    expect(await axe(container)).toHaveNoViolations();
  });
});
