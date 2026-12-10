import { ApiError, createApiClient } from "@/lib/api";
import { delayText, fetchNotices, sortNotices, type Notice } from "@/lib/notices";
import { REASON_LABEL, formatDate } from "@/lib/timing";
import { API_NOTICES, API_NO_NOTICES, SORTED_CODES } from "../helpers/notices-fixtures";

const INVALID = "La respuesta del servidor no es válida. Inténtalo de nuevo.";

function clientFor(body: unknown, status = 200) {
  const fetch = jest.fn().mockResolvedValue({
    ok: status < 300,
    status,
    text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
  });
  return { fetch, request: createApiClient({ baseUrl: "http://api.test", fetch }).request };
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("expected the promise to reject");
}

const notice = (overrides: Partial<Notice>): Notice => ({
  kind: "pause_overdue",
  projectCode: "PRY-2026-001",
  projectName: "Proyecto ficticio",
  phase: 3,
  reason: "client-wait",
  expectedResumption: "2026-12-01",
  daysOverdue: 9,
  ...overrides,
});

describe("delayText", () => {
  it.each([
    [1, "1 día"],
    [2, "2 días"],
    [9, "9 días"],
    [30, "30 días"],
  ])("%i → «%s»", (days, text) => {
    expect(delayText(days)).toBe(text);
  });
});

describe("sortNotices", () => {
  it("orders by days overdue descending and then by project code ascending", () => {
    const sorted = sortNotices([
      notice({ projectCode: "PRY-2026-002", daysOverdue: 3 }),
      notice({ projectCode: "PRY-2026-010", daysOverdue: 9 }),
      notice({ projectCode: "PRY-2026-001", daysOverdue: 3 }),
      notice({ projectCode: "PRY-2026-004", daysOverdue: 9 }),
    ]);
    expect(sorted.map((n) => [n.projectCode, n.daysOverdue])).toEqual([
      ["PRY-2026-004", 9],
      ["PRY-2026-010", 9],
      ["PRY-2026-001", 3],
      ["PRY-2026-002", 3],
    ]);
  });

  it("does not mutate its input", () => {
    const input = [notice({ projectCode: "B", daysOverdue: 1 }), notice({ projectCode: "A", daysOverdue: 2 })];
    sortNotices(input);
    expect(input.map((n) => n.projectCode)).toEqual(["B", "A"]);
  });
});

describe("fetchNotices", () => {
  it("calls GET /api/notices", async () => {
    const { fetch, request } = clientFor(API_NOTICES);
    await fetchNotices(request);
    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe("http://api.test/api/notices");
    expect(init.method).toBe("GET");
  });

  it("maps snake_case to the front model", async () => {
    const { request } = clientFor(API_NOTICES);
    const { notices } = await fetchNotices(request);
    expect(notices.find((n) => n.projectCode === "PRY-2026-003")).toEqual({
      kind: "pause_overdue",
      projectCode: "PRY-2026-003",
      projectName: "Vivienda ficticia (demo)",
      phase: 3,
      reason: "client-wait",
      expectedResumption: "2026-12-01",
      daysOverdue: 9,
    });
  });

  it("sorts by the contract's order even if the server does not", async () => {
    const { request } = clientFor(API_NOTICES);
    const { notices } = await fetchNotices(request);
    expect(notices.map((n) => n.projectCode)).toEqual(SORTED_CODES);
  });

  it("count is the number of notices", async () => {
    const { request } = clientFor(API_NOTICES);
    expect((await fetchNotices(request)).count).toBe(4);
  });

  it("an empty answer gives no notices and count 0", async () => {
    const { request } = clientFor(API_NO_NOTICES);
    expect(await fetchNotices(request)).toEqual({ notices: [], count: 0 });
  });

  it("maps every pause reason onto the existing Spanish labels", async () => {
    const { request } = clientFor(API_NOTICES);
    const { notices } = await fetchNotices(request);
    const labels = Object.fromEntries(notices.map((n) => [n.projectCode, REASON_LABEL[n.reason]]));
    expect(labels).toEqual({
      "PRY-2026-003": "Espera del cliente",
      "PRY-2026-007": "Espera de organismo",
      "PRY-2026-005": "Decisión interna",
      "PRY-2026-009": "Otra",
    });
  });

  it("an unknown reason is shown as «Otra» instead of breaking", async () => {
    const body = { notices: [{ ...API_NOTICES.notices[0], reason: "weather" }], count: 1 };
    const { request } = clientFor(body);
    const [only] = (await fetchNotices(request)).notices;
    expect(REASON_LABEL[only.reason]).toBe("Otra");
  });

  it("the expected resumption is shown as dd/mm/aaaa", async () => {
    const { request } = clientFor(API_NOTICES);
    const { notices } = await fetchNotices(request);
    expect(notices.map((n) => formatDate(n.expectedResumption))).toEqual(["10/11/2026", "01/12/2026", "01/12/2026", "09/12/2026"]);
  });

  it("ignores notice kinds it does not know (and does not count them)", async () => {
    const body = {
      notices: [API_NOTICES.notices[0], { kind: "something_else", project_code: "PRY-2026-099" }],
      count: 2,
    };
    const { request } = clientFor(body);
    const result = await fetchNotices(request);
    expect(result.notices.map((n) => n.projectCode)).toEqual(["PRY-2026-007"]);
    expect(result.count).toBe(1);
  });

  it.each([
    ["null", null],
    ["an array", []],
    ["no notices", { count: 0 }],
    ["notices not an array", { notices: {}, count: 0 }],
    ["a notice that is not an object", { notices: [null], count: 1 }],
    ["a missing project_code", { notices: [{ ...API_NOTICES.notices[0], project_code: undefined }], count: 1 }],
    ["a non-string project_name", { notices: [{ ...API_NOTICES.notices[0], project_name: 3 }], count: 1 }],
    ["a non-number phase", { notices: [{ ...API_NOTICES.notices[0], phase: "3" }], count: 1 }],
    ["a non-string reason", { notices: [{ ...API_NOTICES.notices[0], reason: null }], count: 1 }],
    ["a date that is not ISO", { notices: [{ ...API_NOTICES.notices[0], expected_resumption: "01/12/2026" }], count: 1 }],
    ["a non-number days_overdue", { notices: [{ ...API_NOTICES.notices[0], days_overdue: "9" }], count: 1 }],
  ])("rejects a malformed response (%s) with a Spanish message", async (_name, body) => {
    const { request } = clientFor(body);
    const error = await rejection(fetchNotices(request));
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe(INVALID);
  });

  it("passes API errors through (401 unauthenticated)", async () => {
    const { request } = clientFor({ detail: { code: "unauthenticated", message: "Inicia sesión para continuar." } }, 401);
    const error = await rejection(fetchNotices(request));
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(401);
    expect((error as ApiError).code).toBe("unauthenticated");
  });
});
