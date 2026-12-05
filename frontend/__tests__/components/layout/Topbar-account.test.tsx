/**
 * RGB-2b · Topbar gets an optional `account?: ReactNode` slot (where the app mounts <SessionBadge />).
 *   - Without it (AUTH_MODE=dev, the default) the header is exactly as before: no button, nothing new.
 *   - With it, the node renders inside the banner landmark, after the breadcrumbs.
 */
import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { Topbar } from "@/components/layout/Topbar";

jest.mock("next/navigation", () => ({ usePathname: () => "/portfolio" }));

// RGB-53 review: the invite button is only shown to roles that can invite, so these tests sign in as a partner.
const partner = () => Promise.resolve({ role: "partner", qualifications: [] });

describe("Topbar · account slot", () => {
  it("shows only the invite button in dev mode (no account slot)", async () => {
    render(<Topbar meFetcher={partner} />);
    expect(await screen.findByRole("button", { name: "Invitar a alguien" })).toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(screen.queryByText(/Cerrar sesión/)).not.toBeInTheDocument();
  });

  it("renders the account node inside the header", async () => {
    render(<Topbar meFetcher={partner} account={<span>ana@example.com</span>} />);
    await screen.findByRole("button", { name: "Invitar a alguien" });
    expect(screen.getByRole("banner")).toContainElement(screen.getByText("ana@example.com"));
  });

  it("has no accessibility violations with an account", async () => {
    const { container } = render(<Topbar meFetcher={partner} account={<button type="button">Cerrar sesión</button>} />);
    await screen.findByRole("button", { name: "Invitar a alguien" });
    expect(await axe(container)).toHaveNoViolations();
  });
});
