import { fireEvent, render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import NoticesPage, { metadata } from "@/app/notices/page";
import { API_NOTICES, API_NO_NOTICES, SORTED_CODES, mockFetch } from "../helpers/notices-fixtures";

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

// Contract (RGB-21): /notices is a server-safe shell (PageHead «Avisos» + a client view) that reads
// GET /api/notices from the browser through the default API client, like /to-promote.
function mockApi(body: unknown, status = 200) {
  const fetchMock = mockFetch(body, status);
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  return fetchMock;
}

const originalFetch = globalThis.fetch;
afterAll(() => {
  globalThis.fetch = originalFetch;
});

const rowOf = (table: HTMLElement, code: string) =>
  within(table).getAllByRole("row").find((row) => within(row).queryByText(code)) as HTMLElement;

describe("/notices", () => {
  it("has the title «Avisos» in the metadata", () => {
    expect(metadata.title).toBe("Avisos");
  });

  it("renders a single h1 «Avisos»", async () => {
    mockApi(API_NOTICES);
    render(<NoticesPage />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1, name: "Avisos" })).toBeInTheDocument();
    await screen.findByRole("table");
  });

  it("shows a loading status before the answer", () => {
    globalThis.fetch = jest.fn(() => new Promise(() => {})) as unknown as typeof fetch;
    render(<NoticesPage />);
    expect(screen.getByRole("status")).toHaveTextContent(/Cargando/);
  });

  it("lists the notices from GET /api/notices with the contract's columns", async () => {
    const fetchMock = mockApi(API_NOTICES);
    render(<NoticesPage />);
    const table = await screen.findByRole("table", { name: "Avisos pendientes" });
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/notices$/);
    expect(fetchMock.mock.calls[0][1]?.method).toBe("GET");
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
      "Proyecto",
      "Motivo",
      "Reanudación prevista",
      "Retraso",
    ]);
    expect(within(table).getAllByRole("row")).toHaveLength(1 + API_NOTICES.notices.length);
  });

  it("puts the most overdue first (and the project code breaks ties)", async () => {
    mockApi(API_NOTICES);
    render(<NoticesPage />);
    const table = await screen.findByRole("table", { name: "Avisos pendientes" });
    const codes = within(table)
      .getAllByRole("link")
      .map((link) => SORTED_CODES.find((code) => link.textContent?.includes(code)));
    expect(codes).toEqual(SORTED_CODES);
  });

  it("each row shows reason label, dd/mm/aaaa date and the delay in days", async () => {
    mockApi(API_NOTICES);
    render(<NoticesPage />);
    const table = await screen.findByRole("table", { name: "Avisos pendientes" });
    const row = rowOf(table, "PRY-2026-003");
    expect(within(row).getByText("Vivienda ficticia (demo)")).toBeInTheDocument();
    expect(within(row).getByText("Espera del cliente")).toBeInTheDocument();
    expect(within(row).getByText("01/12/2026")).toBeInTheDocument();
    expect(within(row).getByText("9 días")).toBeInTheDocument();
    const single = rowOf(table, "PRY-2026-007");
    expect(within(single).getByText("Espera de organismo")).toBeInTheDocument();
    expect(within(single).getByText("09/12/2026")).toBeInTheDocument();
    expect(within(single).getByText("1 día")).toBeInTheDocument();
    expect(within(table).queryByText("2026-12-01")).not.toBeInTheDocument();
    expect(within(table).queryByText("client_wait")).not.toBeInTheDocument();
  });

  it("the project links to its «Plan y tiempos»", async () => {
    mockApi(API_NOTICES);
    render(<NoticesPage />);
    const table = await screen.findByRole("table", { name: "Avisos pendientes" });
    const link = within(table).getByRole("link", { name: /PRY-2026-003/ });
    expect(link).toHaveAttribute("href", "/projects/PRY-2026-003/plan-and-timing");
    expect(link).toHaveAccessibleName(/Vivienda ficticia \(demo\)/);
  });

  it("empty: «No hay avisos pendientes.» and no table", async () => {
    mockApi(API_NO_NOTICES);
    render(<NoticesPage />);
    expect(await screen.findByText("No hay avisos pendientes.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("server error: shows its Spanish message and «Reintentar»", async () => {
    mockApi({ detail: { code: "service_unavailable", message: "El servicio no está disponible." } }, 503);
    render(<NoticesPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("El servicio no está disponible.");
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("malformed response: shows the invalid-response message", async () => {
    mockApi({ nope: true });
    render(<NoticesPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("La respuesta del servidor no es válida. Inténtalo de nuevo.");
  });

  it("network failure: a generic Spanish message", async () => {
    globalThis.fetch = jest.fn().mockRejectedValue(new TypeError("Failed to fetch")) as unknown as typeof fetch;
    render(<NoticesPage />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).not.toMatch(/Failed to fetch/);
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("«Reintentar» asks again and shows the list when it works", async () => {
    const failure = { detail: { code: "service_unavailable", message: "El servicio no está disponible." } };
    const fetchMock = jest
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503, text: async () => JSON.stringify(failure) })
      .mockResolvedValue({ ok: true, status: 200, text: async () => JSON.stringify(API_NOTICES) });
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    render(<NoticesPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("table", { name: "Avisos pendientes" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("has no accessibility violations with the list", async () => {
    mockApi(API_NOTICES);
    const { container } = render(<NoticesPage />);
    await screen.findByRole("table");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("has no accessibility violations when empty", async () => {
    mockApi(API_NO_NOTICES);
    const { container } = render(<NoticesPage />);
    await screen.findByText("No hay avisos pendientes.");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("has no accessibility violations on error", async () => {
    mockApi({ detail: { code: "service_unavailable", message: "El servicio no está disponible." } }, 503);
    const { container } = render(<NoticesPage />);
    await screen.findByRole("alert");
    expect(await axe(container)).toHaveNoViolations();
  });
});
