/** RGB-53b · the Topbar renders the «Invitar a alguien» button to the left of the account, also without account. */
import { render, screen } from "@testing-library/react";
import { Topbar } from "@/components/layout/Topbar";

jest.mock("next/navigation", () => ({ usePathname: () => "/portfolio" }));

// RGB-53 review: the button is only shown to roles that can invite, so these tests sign in as a partner.
const partner = () => Promise.resolve({ role: "partner", qualifications: [] });

describe("Topbar invite button", () => {
  it("renders the button without an account (dev mode)", async () => {
    render(<Topbar meFetcher={partner} />);
    expect(await screen.findByRole("button", { name: "Invitar a alguien" })).toBeInTheDocument();
  });

  it("renders the button before the account in the DOM order", async () => {
    render(<Topbar meFetcher={partner} account={<div data-testid="account">Cuenta</div>} />);
    const button = await screen.findByRole("button", { name: "Invitar a alguien" });
    const account = screen.getByTestId("account");
    expect(button.compareDocumentPosition(account) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
