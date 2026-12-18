/**
 * RGB-36 contract of `@/lib/deliverables` (client of `/api/projects/{code}/deliverables`):
 *   fetchDeliverables(code, request?)              -> Promise<Deliverable[]>   GET    .../deliverables
 *   createDeliverable(code, input, request?)       -> Promise<Deliverable>     POST   .../deliverables
 *   editDeliverable(code, id, changes, request?)   -> Promise<Deliverable>     PATCH  .../deliverables/{id}
 *   transitionDeliverable(code, id, action, request?) -> Promise<Deliverable>  POST   .../deliverables/{id}/transitions {action}
 *   `code` and `id` go through encodeURIComponent; ApiError (403/404/409/422) propagates untouched; a body that is not
 *   an array of deliverables (or a deliverable without its id/name/status/version/folder_link/permissions) is
 *   ApiError(200, "invalid_deliverables_response", «La respuesta de los entregables no es válida. Inténtalo de nuevo.»).
 *
 *   Spanish labels: the seven documentary states and the seven transition actions.
 *   TRANSITIONS_BY_STATUS is the server's table, mirrored for showing the valid actions of a state.
 *   ACTION_REASONS and EDIT_REASON explain, in Spanish, who can do each act when the server did not grant it;
 *   lockReason(status) explains why an issued, final or archived document cannot be edited.
 *
 *   Client validation, mirror of the server (the server rules):
 *     validateDeliverableName(draft) -> string | null (trimmed, required, <= 300, storable characters);
 *     validateDeliverableLink(draft) -> string | null (trimmed, required, http/https with a host and no spaces).
 *
 *   Simulated API for the PRY-EJ samples (fictitious, in memory, never the network):
 *     interface DeliverablesApi { list(code); create(code, input); edit(code, id, changes); transition(code, id, action) }
 *     createDeliverablesApi(request?) -> the HTTP one; createSampleDeliverablesApi() -> a fresh in-memory one;
 *     deliverablesApiFor(code) -> the sample API for PRY-EJ-*, the HTTP one otherwise.
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  DOCUMENT_STATUSES,
  EDIT_REASON,
  STATUS_LABELS,
  TRANSITIONS_BY_STATUS,
  createDeliverablesApi,
  createSampleDeliverablesApi,
  createDeliverable,
  deliverablesApiFor,
  editDeliverable,
  fetchDeliverables,
  isWebLink,
  lockReason,
  transitionDeliverable,
  validateDeliverableLink,
  validateDeliverableName,
} from "@/lib/deliverables";
import { API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW } from "../helpers/deliverable-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const failure = (status: number, code: string, message: string, extra: Record<string, unknown> = {}) =>
  json(status, { detail: { code, message, ...extra } });
const INVALID = "La respuesta de los entregables no es válida. Inténtalo de nuevo.";
const PATH = "/api/projects/PRY-2026-001/deliverables";

describe("Spanish labels and transitions", () => {
  it("names the seven documentary states", () => {
    expect(STATUS_LABELS).toEqual({
      draft: "Borrador",
      in_review: "En revisión",
      approved: "Aprobado",
      issued: "Emitido",
      corrected: "Subsanado",
      final: "Final",
      archived: "Archivado",
    });
    expect(DOCUMENT_STATUSES).toEqual(["draft", "in_review", "approved", "issued", "corrected", "final", "archived"]);
  });

  it("names the seven transition actions", () => {
    expect(ACTION_LABELS).toEqual({
      submit: "Enviar a revisión",
      return_to_draft: "Devolver a borrador",
      approve: "Aprobar",
      issue: "Emitir",
      correct: "Subsanar",
      finalize: "Pasar a final",
      archive: "Archivar",
    });
  });

  it("mirrors the server's valid transitions for each state", () => {
    expect(TRANSITIONS_BY_STATUS).toEqual({
      draft: ["submit", "archive"],
      in_review: ["return_to_draft", "approve", "archive"],
      approved: ["issue", "archive"],
      issued: ["correct", "finalize"],
      corrected: ["submit"],
      final: ["archive"],
      archived: [],
    });
  });

  it("says who can do each action and why a locked document cannot be edited", () => {
    expect(ACTION_REASONS.approve).toBe("Solo el líder técnico de este proyecto puede aprobar.");
    expect(ACTION_REASONS.issue).toBe("Solo el firmante habilitado de este proyecto puede emitir.");
    expect(ACTION_REASONS.submit).toBe("Solo el equipo que edita el proyecto puede enviarlo a revisión.");
    expect(EDIT_REASON).toBe("Solo el equipo que edita el proyecto puede modificar este entregable.");
    expect(lockReason("issued")).toMatch(/emitido/i);
    expect(lockReason("issued")).toMatch(/no se puede modificar/i);
    expect(lockReason("final")).toMatch(/no se puede modificar/i);
    expect(lockReason("archived")).toMatch(/no se puede modificar/i);
    expect(lockReason("draft")).toBeNull();
  });
});

describe("fetchDeliverables", () => {
  it("GETs the project's deliverables and returns the array as the API sent it", async () => {
    const { request, fetch } = clientWith(json(200, [API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW]));
    const result = await fetchDeliverables("PRY-2026-001", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    expect(result).toEqual([API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW]);
  });

  it("encodes the code in the path", async () => {
    const { request, fetch } = clientWith(json(200, []));
    await fetchDeliverables("A/B C", request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/A%2FB%20C/deliverables");
  });

  it.each([
    [404, "project_not_found", "No existe el proyecto PRY-2026-999."],
    [403, "forbidden", "No tienes permiso para esta acción sobre el entregable."],
  ])("%s %s is an ApiError carrying the Spanish message", async (status, code, message) => {
    const { request } = clientWith(failure(status, code, message));
    const error = await fetchDeliverables("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
  });

  it.each([
    ["not an array", "texto"],
    ["an object", { deliverables: [] }],
    ["a deliverable without id", [{ ...API_DELIVERABLE_DRAFT, id: undefined }]],
    ["a deliverable without status", [{ ...API_DELIVERABLE_DRAFT, status: "published" }]],
    ["a deliverable without version", [{ ...API_DELIVERABLE_DRAFT, version: "1" }]],
    ["a deliverable without permissions", [{ ...API_DELIVERABLE_DRAFT, permissions: undefined }]],
    ["permissions without actions", [{ ...API_DELIVERABLE_DRAFT, permissions: { can_edit: true } }]],
  ])("a response with %s is invalid_deliverables_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await fetchDeliverables("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_deliverables_response", message: INVALID });
  });
});

describe("createDeliverable", () => {
  it("POSTs the name and the folder link and returns the saved deliverable", async () => {
    const { request, fetch } = clientWith(json(201, API_DELIVERABLE_DRAFT));
    const input = { name: "Memoria descriptiva (ejemplo)", folder_link: "https://ejemplo.example/carpeta" };
    const result = await createDeliverable("PRY-2026-001", input, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual(input);
    expect(result).toEqual(API_DELIVERABLE_DRAFT);
  });

  it("422 invalid_link keeps the server message", async () => {
    const message = "El campo «Enlace» no es válido: debe empezar por http:// o https:// e incluir el dominio.";
    const { request } = clientWith(failure(422, "invalid_link", message, { field: "folder_link" }));
    const error = await createDeliverable("PRY-2026-001", { name: "X", folder_link: "no" }, request).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "invalid_link", field: "folder_link", message });
  });

  it("a response that is not a deliverable is invalid_deliverables_response", async () => {
    const { request } = clientWith(json(201, { ok: true }));
    const error = await createDeliverable("PRY-2026-001", { name: "X", folder_link: "https://ejemplo.example/x" }, request).catch((e) => e);
    expect(error).toMatchObject({ code: "invalid_deliverables_response", message: INVALID });
  });
});

describe("editDeliverable", () => {
  it("PATCHes only the changed fields and returns the saved deliverable", async () => {
    const { request, fetch } = clientWith(json(200, { ...API_DELIVERABLE_DRAFT, name: "Nuevo nombre (ejemplo)" }));
    const result = await editDeliverable("PRY-2026-001", "DLV-EJ-001", { name: "Nuevo nombre (ejemplo)" }, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${PATH}/DLV-EJ-001`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ name: "Nuevo nombre (ejemplo)" });
    expect(result.name).toBe("Nuevo nombre (ejemplo)");
  });

  it("encodes the deliverable id", async () => {
    const { request, fetch } = clientWith(json(200, API_DELIVERABLE_DRAFT));
    await editDeliverable("PRY-2026-001", "A/B", { name: "X" }, request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe(`${PATH}/A%2FB`);
  });

  it("409 deliverable_locked is an ApiError", async () => {
    const { request } = clientWith(failure(409, "deliverable_locked", "El entregable está emitido o cerrado: no se puede modificar."));
    const error = await editDeliverable("PRY-2026-001", "DLV-EJ-001", { name: "X" }, request).catch((e) => e);
    expect(error).toMatchObject({ status: 409, code: "deliverable_locked" });
  });
});

describe("transitionDeliverable", () => {
  it("POSTs the action to /transitions and returns the updated deliverable", async () => {
    const issued = { ...API_DELIVERABLE_DRAFT, status: "issued" };
    const { request, fetch } = clientWith(json(200, issued));
    const result = await transitionDeliverable("PRY-2026-001", "DLV-EJ-001", "issue", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${PATH}/DLV-EJ-001/transitions`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ action: "issue" });
    expect(result.status).toBe("issued");
  });

  it("403 forbidden is an ApiError with the Spanish message", async () => {
    const message = "No tienes permiso para esta acción sobre el entregable. Pueden hacerlo: Firmante habilitado.";
    const { request } = clientWith(failure(403, "forbidden", message));
    const error = await transitionDeliverable("PRY-2026-001", "DLV-EJ-001", "issue", request).catch((e) => e);
    expect(error).toMatchObject({ status: 403, code: "forbidden", message });
  });
});

describe("client validation", () => {
  describe("name", () => {
    it.each(["Memoria descriptiva (ejemplo)", "x", "x".repeat(300)])("%j is valid", (draft) => {
      expect(validateDeliverableName(draft)).toBeNull();
    });

    it.each(["", "   "])("%j is required", (draft) => {
      expect(validateDeliverableName(draft)).toMatch(/obligatorio/);
    });

    it("a name over 300 characters is rejected", () => {
      expect(validateDeliverableName("x".repeat(301))).toMatch(/300/);
    });

    it("unstorable characters are rejected", () => {
      expect(validateDeliverableName("a\u0000b")).toMatch(/caracteres no válidos/);
    });
  });

  describe("folder link", () => {
    it.each(["https://ejemplo.example/carpeta", "http://ejemplo.example/a", "https://ejemplo.example/a?b=1"])("%j is valid", (draft) => {
      expect(validateDeliverableLink(draft)).toBeNull();
      expect(isWebLink(draft)).toBe(true);
    });

    it.each(["", "   "])("%j is required", (draft) => {
      expect(validateDeliverableLink(draft)).toMatch(/obligatorio/);
    });

    it.each(["carpeta compartida", "ftp://ejemplo.example/a", "javascript:alert(1)", "https://", "//ejemplo.example/a", "file:///tmp/a"])(
      "%j is rejected with a message about http/https",
      (draft) => {
        expect(validateDeliverableLink(draft)).toMatch(/https?/);
        expect(isWebLink(draft)).toBe(false);
      },
    );
  });
});

describe("simulated API for the PRY-EJ samples", () => {
  const original = globalThis.fetch;
  let calls: string[] = [];
  beforeEach(() => {
    calls = [];
    globalThis.fetch = (async (url: string) => {
      calls.push(String(url));
      return { ok: true, status: 200, text: async () => JSON.stringify([API_DELIVERABLE_DRAFT]) };
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = original;
  });

  it("an unknown sample is 404 project_not_found", async () => {
    const error = await createSampleDeliverablesApi().list("PRY-NOPE").catch((e) => e);
    expect(error).toMatchObject({ status: 404, code: "project_not_found" });
  });

  it("PRY-EJ-001 (phase 3, project director) has documents in draft, in review, approved and issued", async () => {
    const list = await createSampleDeliverablesApi().list("PRY-EJ-001");
    expect(list.map((d) => d.status)).toEqual(["draft", "in_review", "approved", "issued"]);
    expect(list.every((d) => d.phase === 3)).toBe(true);
    const inReview = list.find((d) => d.status === "in_review")!;
    expect(inReview.permissions).toEqual({ can_edit: true, actions: ["return_to_draft", "archive"] });
    const approved = list.find((d) => d.status === "approved")!;
    expect(approved.permissions.actions).toEqual(["archive"]);
  });

  it("PRY-EJ-003 shows all seven documentary states", async () => {
    const list = await createSampleDeliverablesApi().list("PRY-EJ-003");
    expect(new Set(list.map((d) => d.status))).toEqual(new Set(DOCUMENT_STATUSES));
  });

  it("PRY-EJ-005 (licensed signatory) can issue its approved document: it becomes issued and locked", async () => {
    const api = createSampleDeliverablesApi();
    const approved = (await api.list("PRY-EJ-005")).find((d) => d.status === "approved")!;
    expect(approved.permissions.actions).toContain("issue");
    const issued = await api.transition("PRY-EJ-005", approved.id, "issue");
    expect(issued.status).toBe("issued");
    expect(issued.version).toBe(approved.version);
    expect(issued.signatory).toEqual(expect.any(String));
    expect(issued.issued_at).toEqual(expect.any(String));
    expect(issued.permissions.can_edit).toBe(false);
    expect(issued.permissions.actions).toEqual(["correct", "finalize"]);
    await expect(api.edit("PRY-EJ-005", approved.id, { name: "Otro nombre" })).rejects.toMatchObject({
      status: 409,
      code: "deliverable_locked",
    });
  });

  it("a correction opens version n+1 and clears the signature", async () => {
    const api = createSampleDeliverablesApi();
    const issued = (await api.list("PRY-EJ-005")).find((d) => d.status === "issued")!;
    const corrected = await api.transition("PRY-EJ-005", issued.id, "correct");
    expect(corrected).toMatchObject({ status: "corrected", version: issued.version + 1 });
    expect(corrected.reviewer).toBeNull();
    expect(corrected.approver).toBeNull();
    expect(corrected.signatory).toBeNull();
    expect(corrected.issued_at).toBeNull();
    expect(corrected.permissions.actions).toEqual(["submit"]);
  });

  it("approving is forbidden without the technical lead role, like the server", async () => {
    const api = createSampleDeliverablesApi();
    const inReview = (await api.list("PRY-EJ-001")).find((d) => d.status === "in_review")!;
    const error = await api.transition("PRY-EJ-001", inReview.id, "approve").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 403, code: "forbidden" });
  });

  it("approving records the technical lead and leaves the document ready to issue", async () => {
    const api = createSampleDeliverablesApi();
    const inReview = (await api.list("PRY-EJ-003")).find((d) => d.status === "in_review")!;
    const approved = await api.transition("PRY-EJ-003", inReview.id, "approve");
    expect(approved.status).toBe("approved");
    expect(approved.reviewer).toEqual(expect.any(String));
    expect(approved.approver).toEqual(expect.any(String));
    expect(approved.permissions.actions).toEqual(["issue", "archive"]);
  });

  it("creating validates the name and the link and adds a draft in the project's phase", async () => {
    const api = createSampleDeliverablesApi();
    await expect(api.create("PRY-EJ-001", { name: "  ", folder_link: "https://ejemplo.example/x" })).rejects.toMatchObject({
      status: 422,
      code: "invalid_field",
      field: "name",
    });
    await expect(api.create("PRY-EJ-001", { name: "X", folder_link: "no es un enlace" })).rejects.toMatchObject({
      status: 422,
      code: "invalid_link",
      field: "folder_link",
    });
    const created = await api.create("PRY-EJ-001", { name: "Nuevo documento (ejemplo)", folder_link: "https://ejemplo.example/nuevo" });
    expect(created).toMatchObject({ name: "Nuevo documento (ejemplo)", status: "draft", version: 1, phase: 3 });
    expect(created.permissions).toEqual({ can_edit: true, actions: ["submit", "archive"] });
    expect((await api.list("PRY-EJ-001")).map((d) => d.id)).toContain(created.id);
  });

  it("editing changes the name and the link while the document is not locked", async () => {
    const api = createSampleDeliverablesApi();
    const draft = (await api.list("PRY-EJ-001"))[0];
    const edited = await api.edit("PRY-EJ-001", draft.id, { name: "Nombre corregido (ejemplo)", folder_link: "https://ejemplo.example/otra" });
    expect(edited).toMatchObject({ name: "Nombre corregido (ejemplo)", folder_link: "https://ejemplo.example/otra" });
    expect((await api.list("PRY-EJ-001"))[0]).toEqual(edited);
  });

  it("an invalid transition is 409 invalid_transition", async () => {
    const api = createSampleDeliverablesApi();
    const draft = (await api.list("PRY-EJ-001"))[0];
    await expect(api.transition("PRY-EJ-001", draft.id, "issue")).rejects.toMatchObject({
      status: 409,
      code: "invalid_transition",
    });
  });

  it("each simulated API keeps its own state", async () => {
    const first = createSampleDeliverablesApi();
    const draft = (await first.list("PRY-EJ-001"))[0];
    await first.edit("PRY-EJ-001", draft.id, { name: "Solo en esta instancia (ejemplo)" });
    expect((await createSampleDeliverablesApi().list("PRY-EJ-001"))[0].name).not.toBe("Solo en esta instancia (ejemplo)");
  });

  it("the simulated API never touches the network", async () => {
    const api = createSampleDeliverablesApi();
    await api.list("PRY-EJ-001");
    const draft = (await api.list("PRY-EJ-001"))[0];
    await api.edit("PRY-EJ-001", draft.id, { name: "X (ejemplo)" });
    await api.create("PRY-EJ-001", { name: "Nuevo (ejemplo)", folder_link: "https://ejemplo.example/nuevo" });
    await api.transition("PRY-EJ-001", draft.id, "submit");
    expect(calls).toEqual([]);
  });

  it("deliverablesApiFor: a PRY-EJ sample never touches the network; a real project goes through the API", async () => {
    await deliverablesApiFor("PRY-EJ-001").list("PRY-EJ-001");
    expect(calls).toEqual([]);
    await deliverablesApiFor("PRY-2026-001").list("PRY-2026-001");
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/api\/projects\/PRY-2026-001\/deliverables$/);
  });

  it("createDeliverablesApi uses the given request", async () => {
    const fetch = jest.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "GET" ? json(200, [API_DELIVERABLE_DRAFT]) : json(200, API_DELIVERABLE_DRAFT),
    );
    const request = createApiClient({ baseUrl: "http://api", fetch }).request;
    const api = createDeliverablesApi(request);
    await api.list("PRY-2026-001");
    await api.create("PRY-2026-001", { name: "X", folder_link: "https://ejemplo.example/x" });
    await api.edit("PRY-2026-001", "DLV-EJ-001", { name: "Y" });
    await api.transition("PRY-2026-001", "DLV-EJ-001", "submit");
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init?.method])).toEqual([
      [PATH, "GET"],
      [PATH, "POST"],
      [`${PATH}/DLV-EJ-001`, "PATCH"],
      [`${PATH}/DLV-EJ-001/transitions`, "POST"],
    ]);
  });
});
