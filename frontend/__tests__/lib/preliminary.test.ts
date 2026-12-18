/**
 * RGB-35 contract of `@/lib/preliminary` (client of `/api/projects/{code}/preliminary-package`):
 *   getPreliminaryPackage(code, request?)          -> Promise<PreliminaryPackage>          GET  .../preliminary-package
 *   savePreliminaryPackage(code, update, request?) -> Promise<PreliminaryPackage>          PUT  .../preliminary-package  { fields }
 *   promotePreliminaryPackage(code, request?)      -> Promise<PromotePreliminaryResult>    POST .../preliminary-package/promote
 *   `code` goes through encodeURIComponent; ApiError (403/404/409/422) propagates untouched; a body that is not a package
 *   (not an object; `fields`, `completeness` or `permissions` missing or not objects; `fields.alternatives` or
 *   `fields.materiality_links` not arrays; `completeness.missing` not an array; `permissions.can_edit`/`can_promote` not
 *   booleans; `frozen_version` neither null nor a number) is
 *   ApiError(200, "invalid_preliminary_response", «La respuesta del paquete de anteproyecto no es válida. Inténtalo de nuevo.»).
 *   The promote result is {code, action, previous_phase, current_phase, frozen_version, package}.
 *   PACKAGE_FIELD_IDS (server order) and PACKAGE_FIELD_LABELS / packageFieldLabel(id) (Spanish).
 *
 *   Client validation, mirror of the server (the server rules): validatePreliminaryField(id, draft) -> string | null.
 *     alternatives / materiality_links: one entry per line, trimmed, blank lines dropped; empty is valid (clears).
 *     target_cost: «250000», «1200.5», up to 2 decimals, > 0, <= 1.000.000.000; blank is valid (clears).
 *     client_approval: the date AAAA-MM-DD between 2000 and 2100; blank is valid (clears the approval).
 *   parseLines(draft) -> string[] and parseCost(draft) -> number | null give the values to send.
 *
 *   Simulated API for the PRY-EJ samples (fictitious, in memory, never the network):
 *     interface PreliminaryApi { get(code); save(code, update); promote(code) }
 *     createPreliminaryApi(request?) -> the HTTP one; createSamplePreliminaryApi() -> a fresh in-memory one;
 *     preliminaryApiFor(code) -> the sample API for PRY-EJ-*, the HTTP one otherwise.
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  PACKAGE_FIELD_IDS,
  PACKAGE_FIELD_LABELS,
  createPreliminaryApi,
  createSamplePreliminaryApi,
  getPreliminaryPackage,
  packageFieldLabel,
  parseCost,
  parseLines,
  preliminaryApiFor,
  promotePreliminaryPackage,
  savePreliminaryPackage,
  validatePreliminaryField,
} from "@/lib/preliminary";
import { API_PACKAGE_COMPLETE, API_PACKAGE_FROZEN, API_PROMOTE_PACKAGE_RESULT } from "../helpers/preliminary-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const failure = (status: number, code: string, message: string, extra: Record<string, unknown> = {}) =>
  json(status, { detail: { code, message, ...extra } });
const INVALID = "La respuesta del paquete de anteproyecto no es válida. Inténtalo de nuevo.";
const PATH = "/api/projects/PRY-2026-001/preliminary-package";

describe("labels", () => {
  it("lists the four fields in server order with their Spanish labels", () => {
    expect(PACKAGE_FIELD_IDS).toEqual(["alternatives", "target_cost", "materiality_links", "client_approval"]);
    expect(PACKAGE_FIELD_LABELS).toEqual({
      alternatives: "Alternativas estudiadas",
      target_cost: "Coste objetivo",
      materiality_links: "Materialidad e imágenes",
      client_approval: "Aprobación del cliente",
    });
    expect(packageFieldLabel("materiality_links")).toBe("Materialidad e imágenes");
  });
});

describe("getPreliminaryPackage", () => {
  it("GETs the package and returns it as the API sent it", async () => {
    const { request, fetch } = clientWith(json(200, API_PACKAGE_COMPLETE));
    const result = await getPreliminaryPackage("PRY-2026-001", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    expect(result).toEqual(API_PACKAGE_COMPLETE);
  });

  it("returns the frozen version too", async () => {
    const { request } = clientWith(json(200, API_PACKAGE_FROZEN));
    const result = await getPreliminaryPackage("PRY-2026-001", request);
    expect(result.frozen_version).toBe(1);
    expect(result.permissions).toEqual({ can_edit: false, can_promote: false });
  });

  it("encodes the code in the path", async () => {
    const { request, fetch } = clientWith(json(200, API_PACKAGE_COMPLETE));
    await getPreliminaryPackage("A/B C", request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/A%2FB%20C/preliminary-package");
  });

  it.each([
    [404, "project_not_found", "No existe el proyecto PRY-2026-999."],
    [404, "package_not_found", "El proyecto aún no tiene paquete de anteproyecto."],
  ])("%s %s is an ApiError carrying the Spanish message", async (status, code, message) => {
    const { request } = clientWith(failure(status, code, message));
    const error = await getPreliminaryPackage("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
  });

  const { fields, completeness, permissions, ...rest } = API_PACKAGE_COMPLETE;
  it.each([
    ["not an object", "texto"],
    ["an array", []],
    ["null", null],
    ["no fields", { ...rest, completeness, permissions }],
    ["fields not an object", { ...API_PACKAGE_COMPLETE, fields: "x" }],
    ["alternatives not a list", { ...API_PACKAGE_COMPLETE, fields: { ...fields, alternatives: "x" } }],
    ["links not a list", { ...API_PACKAGE_COMPLETE, fields: { ...fields, materiality_links: null } }],
    ["no completeness", { ...rest, fields, permissions }],
    ["missing not a list", { ...API_PACKAGE_COMPLETE, completeness: { ...completeness, missing: "x" } }],
    ["no permissions", { ...rest, fields, completeness }],
    ["can_promote not boolean", { ...API_PACKAGE_COMPLETE, permissions: { can_edit: true, can_promote: "yes" } }],
    ["frozen_version a string", { ...API_PACKAGE_COMPLETE, frozen_version: "1" }],
  ])("a response with %s is invalid_preliminary_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await getPreliminaryPackage("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_preliminary_response", message: INVALID });
  });
});

describe("savePreliminaryPackage", () => {
  it("PUTs {fields} as JSON and returns the recalculated package", async () => {
    const { request, fetch } = clientWith(json(200, API_PACKAGE_COMPLETE));
    const update = {
      fields: {
        alternatives: ["Rehabilitación integral"],
        target_cost: 250000.5,
        materiality_links: [],
        client_approval: { date: "2026-12-01" },
      },
    };
    const result = await savePreliminaryPackage("PRY-2026-001", update, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual(update);
    expect(result).toEqual(API_PACKAGE_COMPLETE);
  });

  it("a null approval is sent as null (clears it)", async () => {
    const { request, fetch } = clientWith(json(200, API_PACKAGE_COMPLETE));
    await savePreliminaryPackage("PRY-2026-001", { fields: { client_approval: null } }, request);
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ fields: { client_approval: null } });
  });

  it.each([
    [403, "no_authority", "No tienes autoridad para esta acción en la fase 3.", { allowed: ["Socio"] }],
    [409, "package_not_editable", "El paquete de anteproyecto solo se puede editar o promover en la fase 3.", {}],
    [422, "invalid_request", "La petición no es válida.", {}],
  ])("%s %s is an ApiError carrying the Spanish message", async (status, code, message, extra) => {
    const { request } = clientWith(failure(status, code, message, extra));
    const error = await savePreliminaryPackage("PRY-2026-001", { fields: { target_cost: 1 } }, request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
  });

  it("422 invalid_field carries the offending field", async () => {
    const message = "El campo «Materialidad e imágenes» no es válido: debe ser una URL http o https.";
    const { request } = clientWith(failure(422, "invalid_field", message, { field: "materiality_links" }));
    const error = await savePreliminaryPackage("PRY-2026-001", { fields: { materiality_links: ["x"] } }, request).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "invalid_field", field: "materiality_links", message });
  });

  it("a response that is not a package is invalid_preliminary_response", async () => {
    const { request } = clientWith(json(200, { ok: true }));
    const error = await savePreliminaryPackage("PRY-2026-001", { fields: { target_cost: 1 } }, request).catch((e) => e);
    expect(error).toMatchObject({ code: "invalid_preliminary_response", message: INVALID });
  });
});

describe("promotePreliminaryPackage", () => {
  it("POSTs .../promote with no body and returns the transition and the frozen package", async () => {
    const { request, fetch } = clientWith(json(200, API_PROMOTE_PACKAGE_RESULT));
    const result = await promotePreliminaryPackage("PRY-2026-001", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${PATH}/promote`);
    expect(init.method).toBe("POST");
    expect(init.body).toBeUndefined();
    expect(result).toMatchObject({ code: "PRY-2026-001", action: "promote", previous_phase: 3, current_phase: 4, frozen_version: 1 });
    expect(result.package).toEqual(API_PACKAGE_FROZEN);
  });

  it("422 incomplete_deliverable keeps the missing labels", async () => {
    const missing = ["Coste objetivo", "Aprobación del cliente"];
    const { request } = clientWith(failure(422, "incomplete_deliverable", "Faltan 2 requisitos.", { missing }));
    const error = await promotePreliminaryPackage("PRY-2026-001", request).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "incomplete_deliverable", missing });
  });

  it.each([
    ["not an object", "texto"],
    ["no package", { code: "PRY-2026-001", action: "promote", previous_phase: 3, current_phase: 4, frozen_version: 1 }],
    ["a package that is not valid", { ...API_PROMOTE_PACKAGE_RESULT, package: { code: "x" } }],
    ["current_phase not a number", { ...API_PROMOTE_PACKAGE_RESULT, current_phase: "4" }],
  ])("a response with %s is invalid_preliminary_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await promotePreliminaryPackage("PRY-2026-001", request).catch((e) => e);
    expect(error).toMatchObject({ status: 200, code: "invalid_preliminary_response", message: INVALID });
  });
});

describe("client validation", () => {
  describe("alternatives", () => {
    it.each(["", "   ", "Rehabilitación integral", "Una\nDos\n\n  Tres  ", "x".repeat(500)])("%j is valid", (draft) => {
      expect(validatePreliminaryField("alternatives", draft)).toBeNull();
    });

    it("a line over 500 characters is rejected", () => {
      expect(validatePreliminaryField("alternatives", "x".repeat(501))).toMatch(/500 caracteres/);
    });

    it("more than 20 alternatives are rejected; blank lines do not count", () => {
      const twenty = Array.from({ length: 20 }, (_, n) => `Alternativa ${n}`).join("\n");
      expect(validatePreliminaryField("alternatives", `${twenty}\n\n  \n`)).toBeNull();
      expect(validatePreliminaryField("alternatives", `${twenty}\nUna más`)).toMatch(/20/);
    });

    it("unstorable characters are rejected", () => {
      expect(validatePreliminaryField("alternatives", "a\u0000b")).toMatch(/caracteres no válidos/);
    });

    it("parseLines trims and drops blank lines, keeping the order", () => {
      expect(parseLines("  Zeta \n\n Alfa\n   \nBeta")).toEqual(["Zeta", "Alfa", "Beta"]);
      expect(parseLines("   ")).toEqual([]);
    });
  });

  describe("materiality_links", () => {
    it.each(["", "https://ejemplo.example/carpeta", "http://ejemplo.example/a\n\nhttps://ejemplo.example/b"])("%j is valid", (draft) => {
      expect(validatePreliminaryField("materiality_links", draft)).toBeNull();
    });

    it.each(["carpeta compartida", "ftp://ejemplo.example/a", "javascript:alert(1)", "https://", "//ejemplo.example/a", "file:///tmp/a"])(
      "%j is rejected with a message about http/https",
      (draft) => {
        expect(validatePreliminaryField("materiality_links", draft)).toMatch(/https?/);
      },
    );

    it("one bad line among good ones is enough to reject", () => {
      expect(validatePreliminaryField("materiality_links", "https://ejemplo.example/a\nno es un enlace")).not.toBeNull();
    });

    it("a link over 2000 characters and more than 20 links are rejected", () => {
      expect(validatePreliminaryField("materiality_links", `https://ejemplo.example/${"x".repeat(2000)}`)).toMatch(/2000/);
      const many = Array.from({ length: 21 }, (_, n) => `https://ejemplo.example/${n}`).join("\n");
      expect(validatePreliminaryField("materiality_links", many)).toMatch(/20/);
    });
  });

  describe("target_cost", () => {
    it.each(["250000", "1200.5", "1200.50", "0.01", "1000000000", " 250000 ", ""])("%j is valid", (draft) => {
      expect(validatePreliminaryField("target_cost", draft)).toBeNull();
    });

    it.each(["0", "-1", "abc", "250.000 €", "1,5", "1e5", "12.345", "Infinity", "1000000000.01"])("%j is rejected", (draft) => {
      expect(validatePreliminaryField("target_cost", draft)).toMatch(/coste objetivo/i);
    });

    it("parseCost gives the number to send, or null when blank or invalid", () => {
      expect(parseCost(" 1200.50 ")).toBe(1200.5);
      expect(parseCost("250000")).toBe(250000);
      expect(parseCost("")).toBeNull();
      expect(parseCost("0")).toBeNull();
    });
  });

  describe("client_approval", () => {
    it.each(["", "2026-12-01", "2000-01-01", "2100-12-31", "2028-02-29"])("%j is valid", (draft) => {
      expect(validatePreliminaryField("client_approval", draft)).toBeNull();
    });

    it.each(["2026-02-30", "01/12/2026", "1999-12-31", "2101-01-01", "mañana"])("%j is rejected", (draft) => {
      expect(validatePreliminaryField("client_approval", draft)).toMatch(/AAAA-MM-DD/);
    });
  });
});

describe("simulated API for the PRY-EJ samples", () => {
  const original = globalThis.fetch;
  let calls: string[] = [];
  beforeEach(() => {
    calls = [];
    globalThis.fetch = (async (url: string) => {
      calls.push(String(url));
      return { ok: true, status: 200, text: async () => JSON.stringify(API_PACKAGE_COMPLETE) };
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = original;
  });

  it("PRY-EJ-001 (phase 3) is a live, editable package whose completeness matches its fields", async () => {
    const pkg = await createSamplePreliminaryApi().get("PRY-EJ-001");
    expect(pkg.code).toBe("PRY-EJ-001");
    expect(pkg.phase).toBe(3);
    expect(pkg.frozen_version).toBeNull();
    expect(pkg.permissions.can_edit).toBe(true);
    expect(pkg.completeness.complete).toBe(pkg.completeness.missing.length === 0);
    expect(pkg.permissions.can_promote).toBe(pkg.completeness.complete);
  });

  it("saving merges the change, recalculates the checklist and records who registered the approval", async () => {
    const api = createSamplePreliminaryApi();
    await api.save("PRY-EJ-001", { fields: { alternatives: ["Ejemplo A"], target_cost: 180000, materiality_links: ["https://ejemplo.example/a"] } });
    const saved = await api.save("PRY-EJ-001", { fields: { client_approval: { date: "2026-12-01" } } });
    expect(saved.fields.alternatives).toEqual(["Ejemplo A"]);
    expect(saved.fields.target_cost).toBe(180000);
    expect(saved.fields.client_approval?.date).toBe("2026-12-01");
    expect(saved.fields.client_approval?.registered_by).toEqual(expect.any(String));
    expect(saved.fields.client_approval?.registered_by.trim()).not.toBe("");
    expect(saved.completeness).toMatchObject({ missing: [], complete: true });
    expect(saved.permissions).toEqual({ can_edit: true, can_promote: true });
    expect(await api.get("PRY-EJ-001")).toEqual(saved);
  });

  it("clearing a point puts it back in the missing list, in display order", async () => {
    const api = createSamplePreliminaryApi();
    const saved = await api.save("PRY-EJ-001", { fields: { alternatives: [], target_cost: null } });
    expect(saved.completeness.missing.slice(0, 2)).toEqual(["Alternativas estudiadas", "Coste objetivo"]);
    expect(saved.permissions.can_promote).toBe(false);
  });

  it("an invalid value is a 422 invalid_field with the field, like the server", async () => {
    const error = await createSamplePreliminaryApi()
      .save("PRY-EJ-001", { fields: { target_cost: 0 } })
      .catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "invalid_field", field: "target_cost" });
  });

  it("promoting an incomplete package is a 422 with the missing labels", async () => {
    const api = createSamplePreliminaryApi();
    await api.save("PRY-EJ-001", { fields: { client_approval: null } });
    const error = await api.promote("PRY-EJ-001").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "incomplete_deliverable" });
    expect(error.missing).toContain("Aprobación del cliente");
  });

  it("promoting a complete package freezes v1 and moves to phase 4; afterwards it is read-only (409)", async () => {
    const api = createSamplePreliminaryApi();
    await api.save("PRY-EJ-001", {
      fields: {
        alternatives: ["Ejemplo A"],
        target_cost: 180000,
        materiality_links: ["https://ejemplo.example/a"],
        client_approval: { date: "2026-12-01" },
      },
    });
    const result = await api.promote("PRY-EJ-001");
    expect(result).toMatchObject({ code: "PRY-EJ-001", action: "promote", previous_phase: 3, current_phase: 4, frozen_version: 1 });
    expect(result.package).toMatchObject({ phase: 4, frozen_version: 1, permissions: { can_edit: false, can_promote: false } });
    expect(await api.get("PRY-EJ-001")).toEqual(result.package);
    await expect(api.save("PRY-EJ-001", { fields: { target_cost: 1 } })).rejects.toMatchObject({ status: 409, code: "package_not_editable" });
    await expect(api.promote("PRY-EJ-001")).rejects.toMatchObject({ status: 409, code: "package_not_editable" });
  });

  it.each(["PRY-EJ-003", "PRY-EJ-005", "PRY-EJ-006"])("%s (past phase 3) is a complete frozen v1, read-only", async (code) => {
    const pkg = await createSamplePreliminaryApi().get(code);
    expect(pkg.frozen_version).toBe(1);
    expect(pkg.phase).toBeGreaterThan(3);
    expect(pkg.completeness.complete).toBe(true);
    expect(pkg.permissions).toEqual({ can_edit: false, can_promote: false });
  });

  it.each(["PRY-EJ-002", "PRY-EJ-004", "PRY-EJ-007"])("%s (before phase 3) has no package: 404 package_not_found", async (code) => {
    await expect(createSamplePreliminaryApi().get(code)).rejects.toMatchObject({ status: 404, code: "package_not_found" });
  });

  it("each simulated API keeps its own state", async () => {
    const first = createSamplePreliminaryApi();
    await first.save("PRY-EJ-001", { fields: { target_cost: 123 } });
    expect((await createSamplePreliminaryApi().get("PRY-EJ-001")).fields.target_cost).not.toBe(123);
  });

  it("the simulated API never touches the network", async () => {
    const api = createSamplePreliminaryApi();
    await api.get("PRY-EJ-001");
    await api.save("PRY-EJ-001", { fields: { target_cost: 1 } });
    await api.promote("PRY-EJ-001").catch(() => undefined);
    expect(calls).toEqual([]);
  });

  it("preliminaryApiFor: a PRY-EJ sample never touches the network; a real project goes through the API", async () => {
    await preliminaryApiFor("PRY-EJ-001").get("PRY-EJ-001");
    expect(calls).toEqual([]);
    await preliminaryApiFor("PRY-2026-001").get("PRY-2026-001");
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/api\/projects\/PRY-2026-001\/preliminary-package$/);
  });

  it("createPreliminaryApi uses the given request", async () => {
    const { request, fetch } = clientWith(json(200, API_PACKAGE_COMPLETE));
    const api = createPreliminaryApi(request);
    await api.get("PRY-2026-001");
    await api.save("PRY-2026-001", { fields: { target_cost: 1 } });
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init.method])).toEqual([
      [PATH, "GET"],
      [PATH, "PUT"],
    ]);
  });
});
