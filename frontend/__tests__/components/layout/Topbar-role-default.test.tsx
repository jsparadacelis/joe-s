/**
 * RGB-53 review fix 2 · without `meFetcher`, Topbar asks `fetchMe({ request })` with the default API client
 * (the one that works in `dev` and `supabase` modes). fetchMe is stubbed; canInvite stays real.
 */
import { render, screen } from "@testing-library/react";
import { Topbar } from "@/components/layout/Topbar";
import { request } from "@/lib/api";
import { fetchMe } from "@/lib/me";

jest.mock("next/navigation", () => ({ usePathname: () => "/portfolio" }));
jest.mock("@/lib/me", () => ({
  ...jest.requireActual("@/lib/me"),
  fetchMe: jest.fn(),
}));

const mockFetchMe = fetchMe as jest.MockedFunction<typeof fetchMe>;

describe("Topbar default role source", () => {
  beforeEach(() => mockFetchMe.mockReset());

  it("asks fetchMe with the default API client and shows the button to a partner", async () => {
    mockFetchMe.mockResolvedValue({ role: "partner", qualifications: [] });
    render(<Topbar />);
    expect(await screen.findByRole("button", { name: "Invitar a alguien" })).toBeInTheDocument();
    expect(mockFetchMe).toHaveBeenCalledTimes(1);
    expect(mockFetchMe).toHaveBeenCalledWith(expect.objectContaining({ request }));
  });
});
