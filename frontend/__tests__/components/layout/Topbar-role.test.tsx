/**
 * RGB-53 review fixes 2 and 3 · the header only offers «Invitar a alguien» to roles that can invite.
 *   Topbar gets `meFetcher?: () => Promise<Me>` (defaults to fetchMe with the default API client).
 *   It renders InviteButton only when canInvite(me.role); nothing while loading or if the fetch fails.
 *   The header button does not wrap (`whitespace-nowrap`).
 */
import { act, render, screen } from "@testing-library/react";
import { Topbar } from "@/components/layout/Topbar";
import type { Me } from "@/lib/me";

jest.mock("next/navigation", () => ({ usePathname: () => "/portfolio" }));

const INVITE = { name: "Invitar a alguien" };
const meWith = (role: string): Me => ({ role, qualifications: [] });

/** Lets the me promise settle and React commit whatever it renders after it. */
async function settle() {
  for (let i = 0; i < 5; i += 1) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe("Topbar invite button by role", () => {
  it.each(["partner", "director"])("shows the button to %s", async (role) => {
    const meFetcher = jest.fn().mockResolvedValue(meWith(role));
    render(<Topbar meFetcher={meFetcher} />);
    expect(await screen.findByRole("button", INVITE)).toBeInTheDocument();
    expect(meFetcher).toHaveBeenCalledTimes(1);
  });

  it.each(["architect", "project_director", "technical_lead", "site_collaborator", "administration"])(
    "hides the button from %s once the role is known",
    async (role) => {
      const meFetcher = jest.fn().mockResolvedValue(meWith(role));
      render(<Topbar meFetcher={meFetcher} />);
      await settle();
      expect(meFetcher).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("button", INVITE)).not.toBeInTheDocument();
    },
  );

  it("does not show the button while the role is loading", async () => {
    const meFetcher = jest.fn(() => new Promise<Me>(() => {}));
    render(<Topbar meFetcher={meFetcher} />);
    await settle();
    expect(meFetcher).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", INVITE)).not.toBeInTheDocument();
  });

  it("does not show the button when the role cannot be fetched", async () => {
    const meFetcher = jest.fn().mockRejectedValue(new Error("network down"));
    render(<Topbar meFetcher={meFetcher} />);
    await settle();
    expect(meFetcher).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", INVITE)).not.toBeInTheDocument();
  });

  it("keeps the breadcrumbs and the account while the button is hidden", async () => {
    const meFetcher = jest.fn().mockResolvedValue(meWith("architect"));
    render(<Topbar meFetcher={meFetcher} account={<span>ana@example.com</span>} />);
    await settle();
    expect(screen.getByRole("navigation", { name: "Migas de pan" })).toBeInTheDocument();
    expect(screen.getByRole("banner")).toContainElement(screen.getByText("ana@example.com"));
  });
});

describe("Topbar invite button layout (360 px)", () => {
  it("does not wrap the button text", async () => {
    render(<Topbar meFetcher={jest.fn().mockResolvedValue(meWith("partner"))} />);
    expect(await screen.findByRole("button", INVITE)).toHaveClass("whitespace-nowrap");
  });
});
