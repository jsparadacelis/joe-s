import { render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { Sidebar } from "@/components/layout/Sidebar";
import { NAV_ITEMS } from "@/lib/nav";
import { API_NOTICES, API_NO_NOTICES } from "../../helpers/notices-fixtures";
import { API_TO_PROMOTE } from "../../helpers/to-promote-fixtures";

// Contract (RGB-21): the Sidebar has an «Avisos» entry (/notices) with `<NoticeCountBadge />` inside its
// link only. A failed `GET /api/notices` hides the count without breaking the sidebar.
const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({ usePathname: () => mockPathname() }));

const originalFetch = globalThis.fetch;
type Answer = { body: unknown; status?: number };

/** Routes the default client's requests: /api/notices and /api/to-promote get their own answers. */
function mockApi(notices: Answer, toPromote: Answer = { body: API_TO_PROMOTE }) {
  const fetchMock = jest.fn(async (url: string) => {
    const { body, status = 200 } = String(url).endsWith("/api/notices") ? notices : toPromote;
    return { ok: status < 300, status, text: async () => JSON.stringify(body) };
  });
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  return fetchMock;
}
const noticeCalls = (fetchMock: jest.Mock) => fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/api/notices"));

beforeEach(() => mockPathname.mockReturnValue("/portfolio"));
afterEach(() => {
  globalThis.fetch = originalFetch;
});

describe("Sidebar notice-count badge", () => {
  it("has an «Avisos» link to /notices", async () => {
    mockApi({ body: API_NO_NOTICES });
    render(<Sidebar />);
    expect(screen.getByRole("link", { name: /^Avisos/ })).toHaveAttribute("href", "/notices");
  });

  it("marks «Avisos» as the current page on /notices", () => {
    mockApi({ body: API_NO_NOTICES });
    mockPathname.mockReturnValue("/notices");
    render(<Sidebar />);
    expect(screen.getByRole("link", { name: /^Avisos/ })).toHaveAttribute("aria-current", "page");
  });

  it("shows the count inside the «Avisos» link and in no other link", async () => {
    mockApi({ body: API_NOTICES });
    render(<Sidebar />);
    const badge = await screen.findByLabelText("4 avisos pendientes");
    const link = screen.getByRole("link", { name: /^Avisos/ });
    expect(link).toContainElement(badge);
    expect(link).toHaveAccessibleName("Avisos 4 avisos pendientes");
    for (const other of screen.getAllByRole("link").filter((l) => l !== link)) {
      expect(within(other).queryByLabelText(/avisos? pendientes?/)).not.toBeInTheDocument();
    }
  });

  it("shows no count when there are no notices", async () => {
    const fetchMock = mockApi({ body: API_NO_NOTICES });
    render(<Sidebar />);
    await waitFor(() => expect(noticeCalls(fetchMock)).toHaveLength(1));
    await Promise.resolve();
    expect(screen.queryByLabelText(/avisos? pendientes?/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Avisos" })).toBeInTheDocument();
  });

  it("does not break the sidebar when the request fails", async () => {
    const fetchMock = mockApi({ body: { detail: { code: "service_unavailable", message: "No disponible" } }, status: 503 });
    render(<Sidebar />);
    await waitFor(() => expect(noticeCalls(fetchMock)).toHaveLength(1));
    await Promise.resolve();
    expect(screen.queryByLabelText(/avisos? pendientes?/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Avisos" })).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(NAV_ITEMS.length);
    // The other badge keeps working.
    expect(await screen.findByLabelText("2 proyectos listos para promover")).toBeInTheDocument();
  });

  it("has no accessibility violations with both badges", async () => {
    mockApi({ body: API_NOTICES });
    const { container } = render(<Sidebar />);
    await screen.findByLabelText("4 avisos pendientes");
    await screen.findByLabelText("2 proyectos listos para promover");
    expect(await axe(container)).toHaveNoViolations();
  });
});
