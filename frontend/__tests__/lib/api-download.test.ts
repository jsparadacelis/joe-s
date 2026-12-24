/** RGB-44 · `download(path, { signal })` of `createApiClient`: a binary GET sharing token, base URL and errors with `request`. */
import { createApiClient } from "@/lib/api";

const BASE = "https://api.example.test";
const blob = new Blob(["content"]);
const file = (disposition: string | null = 'attachment; filename="a.json"') => ({
  ok: true,
  status: 200,
  text: async () => "",
  blob: async () => blob,
  headers: { get: (name: string) => (name.toLowerCase() === "content-disposition" ? disposition : null) },
});
const failure = (status: number, text: string) => ({ ok: false, status, text: async () => text });
const clientWith = (fetch: jest.Mock, getToken?: () => string) => createApiClient({ baseUrl: `${BASE}/`, fetch, getToken });

describe("download", () => {
  it("returns the blob and the Content-Disposition header", async () => {
    const fetch = jest.fn().mockResolvedValue(file());
    await expect(clientWith(fetch).download("/api/export/study.json")).resolves.toEqual({
      blob,
      contentDisposition: 'attachment; filename="a.json"',
    });
    expect(fetch.mock.calls[0][0]).toBe(`${BASE}/api/export/study.json`);
    expect(fetch.mock.calls[0][1].method).toBe("GET");
  });

  it("returns null when the header is missing", async () => {
    const result = await clientWith(jest.fn().mockResolvedValue(file(null))).download("/x");
    expect(result.contentDisposition).toBeNull();
  });

  it("sends the token in the header and never in the URL", async () => {
    const fetch = jest.fn().mockResolvedValue(file());
    await clientWith(fetch, () => "secret-token").download("/api/export/study.zip");
    expect(fetch.mock.calls[0][1].headers).toEqual({ Authorization: "Bearer secret-token" });
    expect(fetch.mock.calls[0][0]).not.toContain("secret-token");
  });

  it("passes the abort signal on", async () => {
    const fetch = jest.fn().mockResolvedValue(file());
    const { signal } = new AbortController();
    await clientWith(fetch).download("/x", { signal });
    expect(fetch.mock.calls[0][1].signal).toBe(signal);
  });

  it.each([
    [403, "no_authority", "No tienes permiso para exportar."],
    [404, "sheet_not_found", "El proyecto aún no tiene ficha."],
  ])("a %s keeps the code and message of the server", async (status, code, message) => {
    const fetch = jest.fn().mockResolvedValue(failure(status, JSON.stringify({ detail: { code, message } })));
    await expect(clientWith(fetch).download("/x")).rejects.toMatchObject({ name: "ApiError", status, code, message });
  });

  it("a 500 without JSON is a generic message", async () => {
    const fetch = jest.fn().mockResolvedValue(failure(500, "<html>Internal Server Error</html>"));
    await expect(clientWith(fetch).download("/x")).rejects.toMatchObject({
      status: 500,
      code: "unexpected_error",
      message: "Ocurrió un error inesperado. Inténtalo de nuevo.",
    });
  });

  it("a network failure is a network error", async () => {
    const fetch = jest.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(clientWith(fetch).download("/x")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });

  it("a connection lost halfway through the body is a network error", async () => {
    const fetch = jest.fn().mockResolvedValue({ ...file(), blob: async () => Promise.reject(new TypeError("terminated")) });
    await expect(clientWith(fetch).download("/x")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });

  it("does not call the API when the session cannot be read", async () => {
    const fetch = jest.fn();
    const client = clientWith(fetch, () => {
      throw new Error("no session");
    });
    await expect(client.download("/x")).rejects.toMatchObject({ status: 0, code: "network_error" });
    expect(fetch).not.toHaveBeenCalled();
  });
});
