import { render, screen, waitFor } from "@testing-library/react";
import { axe } from "jest-axe";
import { NoticeCountBadge } from "@/components/layout/NoticeCountBadge";
import { ApiError } from "@/lib/api";
import type { Notices } from "@/lib/notices";
import { API_NOTICES, mockFetch } from "../../helpers/notices-fixtures";

// Contract (RGB-21): `NoticeCountBadge` works like `ReadyCountBadge`. It sits next to «Avisos», loads
// `GET /api/notices` (only `count` is used), reloads when the route changes, renders nothing for 0,
// while loading or on any failure, and only calls the API in dev mode or in supabase mode with a session.
const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({ usePathname: () => mockPathname() }));

const mockBrowserToken = jest.fn();
jest.mock("@/lib/supabase/client", () => ({ getBrowserToken: () => mockBrowserToken() }));

const withCount = (count: number): Notices => ({ count, notices: [] });
const originalMode = process.env.NEXT_PUBLIC_AUTH_MODE;
const originalFetch = globalThis.fetch;

beforeEach(() => {
  delete process.env.NEXT_PUBLIC_AUTH_MODE; // dev
  mockPathname.mockReturnValue("/portfolio");
  mockBrowserToken.mockReset();
});
afterEach(() => {
  if (originalMode === undefined) delete process.env.NEXT_PUBLIC_AUTH_MODE;
  else process.env.NEXT_PUBLIC_AUTH_MODE = originalMode;
  globalThis.fetch = originalFetch;
});

describe("NoticeCountBadge", () => {
  it("shows the count with a plural accessible name", async () => {
    render(<NoticeCountBadge fetcher={jest.fn().mockResolvedValue(withCount(3))} />);
    expect(await screen.findByLabelText("3 avisos pendientes")).toHaveTextContent("3");
  });

  it("uses the singular for one notice", async () => {
    render(<NoticeCountBadge fetcher={jest.fn().mockResolvedValue(withCount(1))} />);
    expect(await screen.findByLabelText("1 aviso pendiente")).toHaveTextContent("1");
  });

  it("renders nothing for 0", async () => {
    const fetcher = jest.fn().mockResolvedValue(withCount(0));
    const { container } = render(<NoticeCountBadge fetcher={fetcher} />);
    await waitFor(() => expect(fetcher).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing while loading", () => {
    const { container } = render(<NoticeCountBadge fetcher={jest.fn(() => new Promise<Notices>(() => {}))} />);
    expect(container).toBeEmptyDOMElement();
  });

  it.each([
    ["ApiError", new ApiError(503, "service_unavailable", "No disponible")],
    ["generic error", new Error("boom")],
  ])("renders nothing and does not throw when the load fails (%s)", async (_name, error) => {
    const fetcher = jest.fn().mockRejectedValue(error);
    const { container } = render(<NoticeCountBadge fetcher={fetcher} />);
    await waitFor(() => expect(fetcher).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("reloads when the route changes and shows the new count", async () => {
    const fetcher = jest.fn().mockResolvedValueOnce(withCount(2)).mockResolvedValueOnce(withCount(1));
    const { rerender } = render(<NoticeCountBadge fetcher={fetcher} />);
    await screen.findByLabelText("2 avisos pendientes");
    mockPathname.mockReturnValue("/projects/PRY-2026-003/plan-and-timing");
    rerender(<NoticeCountBadge fetcher={fetcher} />);
    expect(await screen.findByLabelText("1 aviso pendiente")).toBeInTheDocument();
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("hides the badge when a reload after navigating fails", async () => {
    const fetcher = jest.fn().mockResolvedValueOnce(withCount(2)).mockRejectedValueOnce(new Error("down"));
    const { rerender } = render(<NoticeCountBadge fetcher={fetcher} />);
    await screen.findByLabelText("2 avisos pendientes");
    mockPathname.mockReturnValue("/settings");
    rerender(<NoticeCountBadge fetcher={fetcher} />);
    await waitFor(() => expect(screen.queryByLabelText(/avisos? pendientes?/)).not.toBeInTheDocument());
  });

  it("ignores a stale response that arrives after a newer one", async () => {
    let resolveFirst: (value: Notices) => void = () => {};
    const fetcher = jest
      .fn()
      .mockReturnValueOnce(new Promise<Notices>((resolve) => (resolveFirst = resolve)))
      .mockResolvedValueOnce(withCount(1));
    const { rerender } = render(<NoticeCountBadge fetcher={fetcher} />);
    mockPathname.mockReturnValue("/settings");
    rerender(<NoticeCountBadge fetcher={fetcher} />);
    await screen.findByLabelText("1 aviso pendiente");
    resolveFirst(withCount(5));
    await Promise.resolve();
    expect(screen.getByLabelText("1 aviso pendiente")).toBeInTheDocument();
    expect(screen.queryByLabelText("5 avisos pendientes")).not.toBeInTheDocument();
  });

  it("supabase mode without a session: does not call and renders nothing", async () => {
    process.env.NEXT_PUBLIC_AUTH_MODE = "supabase";
    mockBrowserToken.mockResolvedValue(null);
    const fetcher = jest.fn().mockResolvedValue(withCount(2));
    const { container } = render(<NoticeCountBadge fetcher={fetcher} />);
    await waitFor(() => expect(mockBrowserToken).toHaveBeenCalled());
    await Promise.resolve();
    expect(fetcher).not.toHaveBeenCalled();
    expect(container).toBeEmptyDOMElement();
  });

  it("supabase mode with a session: calls", async () => {
    process.env.NEXT_PUBLIC_AUTH_MODE = "supabase";
    mockBrowserToken.mockResolvedValue("token-abc");
    const fetcher = jest.fn().mockResolvedValue(withCount(2));
    render(<NoticeCountBadge fetcher={fetcher} />);
    await screen.findByLabelText("2 avisos pendientes");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  describe("default fetcher (no prop)", () => {
    it("GET /api/notices through the default client and shows its count", async () => {
      const fetchMock = mockFetch(API_NOTICES);
      globalThis.fetch = fetchMock as unknown as typeof fetch;
      render(<NoticeCountBadge />);
      expect(await screen.findByLabelText("4 avisos pendientes")).toBeInTheDocument();
      expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/notices$/);
    });

    it("a malformed response hides the badge", async () => {
      globalThis.fetch = mockFetch({}) as unknown as typeof fetch;
      const { container } = render(<NoticeCountBadge />);
      await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
      await Promise.resolve();
      expect(container).toBeEmptyDOMElement();
    });

    it("a 401 hides the badge", async () => {
      globalThis.fetch = mockFetch({ detail: { code: "unauthenticated", message: "Inicia sesión." } }, 401) as unknown as typeof fetch;
      const { container } = render(<NoticeCountBadge />);
      await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
      await Promise.resolve();
      expect(container).toBeEmptyDOMElement();
    });
  });

  it("has no accessibility violations inside a link", async () => {
    const { container } = render(
      <a href="/notices">
        Avisos <NoticeCountBadge fetcher={jest.fn().mockResolvedValue(withCount(2))} />
      </a>,
    );
    await screen.findByLabelText("2 avisos pendientes");
    expect(await axe(container)).toHaveNoViolations();
  });
});
