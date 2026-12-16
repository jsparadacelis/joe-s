/**
 * RGB-38 contract of `@/lib/change-requests` (client of `/api/projects/{code}/change-requests`, see
 * backend/app/api/change_request_routes.py and backend/app/changes/domain/):
 *
 *   Types: ChangeStatus, ChangeAction, DecisionMedium, ImpactAreaName, ImpactArea {applies, description}, Impact
 *   (the five areas), ChangeRequestPermissions {can_edit, actions}, ChangeRequest (the server JSON: id, origin, cause,
 *   description, impact, options, recommendation, decision, affected_documents, status, version, decision_date,
 *   decision_medium, decided_by, permissions), ChangeRequestForm (the eight form fields), ChangeRequestEdit
 *   (Partial<ChangeRequestForm>), Decision {decision_date, decision_medium}, DeliverableOption {id, name}.
 *
 *   HTTP client (ApiError 403/404/409/422 propagates untouched; `code` and `id` go through encodeURIComponent):
 *     fetchChangeRequests(code, request?)                        GET   .../change-requests
 *     createChangeRequest(code, form, request?)                  POST  .../change-requests            (201)
 *     editChangeRequest(code, id, changes, request?)             PATCH .../change-requests/{id}
 *     transitionChangeRequest(code, id, action, decision?, request?)
 *                                                                POST  .../change-requests/{id}/transitions
 *         body {action} or, with a decision, {action, decision_date, decision_medium}
 *     fetchDeliverableOptions(code, request?)                    GET   /api/projects/{code}/deliverables -> [{id, name}]
 *   A body that is not a (list of) change request(s) with id/status/version/impact/permissions{can_edit, actions} is
 *   ApiError(200, "invalid_change_requests_response", «La respuesta de los cambios no es válida. Inténtalo de nuevo.»);
 *   a deliverables body that is not a list of {id, name} is ApiError(200, "invalid_deliverables_response",
 *   «La respuesta de los entregables no es válida. Inténtalo de nuevo.»).
 *
 *   Spanish labels and rules: CHANGE_STATUSES, STATUS_LABELS, CHANGE_ACTIONS, ACTION_LABELS, TRANSITIONS_BY_STATUS
 *   (the server table), ACTION_REASONS, EDIT_REASON, lockReason(status), IMPACT_AREAS, IMPACT_LABELS,
 *   DECISION_MEDIUMS, MEDIUM_LABELS, DECISION_ACTIONS (["approve", "reject"]).
 *
 *   Client validation, mirror of the server (keys are the server's field names, e.g. "impact.scope"):
 *     emptyChangeRequestForm() -> ChangeRequestForm; formOf(change) -> ChangeRequestForm;
 *     validateChangeRequestForm(form) -> Record<string, string> (empty when valid);
 *     validateDecision({decision_date, decision_medium}) -> Record<string, string>;
 *     isWebLink(text), isDeliverableId(text) (canonical lowercase UUID, like the server).
 *
 *   Simulated API for the PRY-EJ samples (fictitious, in memory, never the network):
 *     interface ChangeRequestsApi { list(code); create(code, form); edit(code, id, changes);
 *       transition(code, id, action, decision?); deliverables(code) }
 *     createChangeRequestsApi(request?) -> the HTTP one; createSampleChangeRequestsApi() -> a fresh in-memory one;
 *     changeRequestsApiFor(code) -> the sample API for PRY-EJ-*, the HTTP one otherwise.
 *     PRY-EJ-001: the editing team (no decisions) with a proposed, an analyzed, an approved and a rejected change;
 *     PRY-EJ-003: the project director, with the five states; PRY-EJ-002: no changes.
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  CHANGE_ACTIONS,
  CHANGE_STATUSES,
  DECISION_ACTIONS,
  DECISION_MEDIUMS,
  EDIT_REASON,
  IMPACT_AREAS,
  IMPACT_LABELS,
  MEDIUM_LABELS,
  STATUS_LABELS,
  TRANSITIONS_BY_STATUS,
  changeRequestsApiFor,
  createChangeRequest,
  createChangeRequestsApi,
  createSampleChangeRequestsApi,
  editChangeRequest,
  emptyChangeRequestForm,
  fetchChangeRequests,
  fetchDeliverableOptions,
  formOf,
  isDeliverableId,
  isWebLink,
  lockReason,
  transitionChangeRequest,
  validateChangeRequestForm,
  validateDecision,
  type ChangeRequestForm,
} from "@/lib/change-requests";
import {
  API_CHANGE_ANALYZED,
  API_CHANGE_APPROVED,
  API_CHANGE_PROPOSED,
  DELIVERABLE_PLANS,
  NO_IMPACT,
} from "../helpers/change-request-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const failure = (status: number, code: string, message: string, extra: Record<string, unknown> = {}) =>
  json(status, { detail: { code, message, ...extra } });
const INVALID = "La respuesta de los cambios no es válida. Inténtalo de nuevo.";
const PATH = "/api/projects/PRY-2026-001/change-requests";
const ID = API_CHANGE_PROPOSED.id;

function validForm(overrides: Partial<ChangeRequestForm> = {}): ChangeRequestForm {
  return {
    origin: "Petición del promotor (ejemplo)",
    cause: "Más espacio (ejemplo)",
    description: "Ampliar la planta (ejemplo)",
    impact: { ...NO_IMPACT, scope: { applies: true, description: "Un dormitorio más (ejemplo)." } },
    options: ["Ampliar hacia el patio (ejemplo)"],
    recommendation: "Ampliar hacia el patio (ejemplo).",
    decision: "",
    affected_documents: [],
    ...overrides,
  };
}

describe("Spanish labels and transitions", () => {
  it("names the five states", () => {
    expect(CHANGE_STATUSES).toEqual(["proposed", "analyzed", "approved", "rejected", "implemented"]);
    expect(STATUS_LABELS).toEqual({
      proposed: "Propuesto",
      analyzed: "Analizado",
      approved: "Aprobado",
      rejected: "Rechazado",
      implemented: "Implantado",
    });
  });

  it("names the four actions and mirrors the server's transitions", () => {
    expect(CHANGE_ACTIONS).toEqual(["analyze", "approve", "reject", "implement"]);
    expect(ACTION_LABELS).toEqual({ analyze: "Analizar", approve: "Aprobar", reject: "Rechazar", implement: "Implantar" });
    expect(TRANSITIONS_BY_STATUS).toEqual({
      proposed: ["analyze"],
      analyzed: ["approve", "reject"],
      approved: ["implement"],
      rejected: [],
      implemented: [],
    });
    expect(DECISION_ACTIONS).toEqual(["approve", "reject"]);
  });

  it("names the impact areas and the decision mediums", () => {
    expect(IMPACT_AREAS).toEqual(["scope", "design", "regulation", "schedule", "documentation"]);
    expect(IMPACT_LABELS).toEqual({
      scope: "Alcance",
      design: "Diseño",
      regulation: "Normativa",
      schedule: "Plazo",
      documentation: "Documentación",
    });
    expect(DECISION_MEDIUMS).toEqual(["email", "meeting", "signature", "other"]);
    expect(MEDIUM_LABELS).toEqual({ email: "Correo", meeting: "Reunión", signature: "Firma", other: "Otro" });
  });

  it("says who can do each action and why a decided change cannot be edited", () => {
    expect(ACTION_REASONS.approve).toBe("Solo el director de proyecto puede registrar la decisión del promotor.");
    expect(ACTION_REASONS.reject).toBe("Solo el director de proyecto puede registrar la decisión del promotor.");
    expect(ACTION_REASONS.analyze).toBe("Solo el equipo que edita el proyecto puede analizar el cambio.");
    expect(ACTION_REASONS.implement).toBe("Solo el equipo que edita el proyecto puede implantar el cambio.");
    expect(EDIT_REASON).toBe("Solo el equipo que edita el proyecto puede modificar este cambio.");
    expect(lockReason("approved")).toBe("El cambio está aprobado: ya no se puede modificar.");
    expect(lockReason("rejected")).toBe("El cambio está rechazado: ya no se puede modificar.");
    expect(lockReason("implemented")).toBe("El cambio está implantado: ya no se puede modificar.");
    expect(lockReason("proposed")).toBeNull();
    expect(lockReason("analyzed")).toBeNull();
  });
});

describe("fetchChangeRequests", () => {
  it("GETs the project's change requests and returns them as the API sent them", async () => {
    const { request, fetch } = clientWith(json(200, [API_CHANGE_PROPOSED, API_CHANGE_ANALYZED]));
    const result = await fetchChangeRequests("PRY-2026-001", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    expect(result).toEqual([API_CHANGE_PROPOSED, API_CHANGE_ANALYZED]);
  });

  it("encodes the code in the path", async () => {
    const { request, fetch } = clientWith(json(200, []));
    await fetchChangeRequests("A/B C", request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/A%2FB%20C/change-requests");
  });

  it.each([
    [404, "project_not_found", "No existe el proyecto PRY-2026-999."],
    [403, "forbidden", "No tienes permiso para esta acción sobre el cambio. Pueden hacerlo: Director de proyecto."],
  ])("%s %s is an ApiError carrying the Spanish message", async (status, code, message) => {
    const { request } = clientWith(failure(status, code, message));
    const error = await fetchChangeRequests("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
  });

  it.each([
    ["not an array", "texto"],
    ["an object", { change_requests: [] }],
    ["a change without id", [{ ...API_CHANGE_PROPOSED, id: undefined }]],
    ["an unknown status", [{ ...API_CHANGE_PROPOSED, status: "draft" }]],
    ["a version that is not a number", [{ ...API_CHANGE_PROPOSED, version: "1" }]],
    ["a change without impact", [{ ...API_CHANGE_PROPOSED, impact: undefined }]],
    ["a change without permissions", [{ ...API_CHANGE_PROPOSED, permissions: undefined }]],
    ["permissions without actions", [{ ...API_CHANGE_PROPOSED, permissions: { can_edit: true } }]],
  ])("a response with %s is invalid_change_requests_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await fetchChangeRequests("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_change_requests_response", message: INVALID });
  });
});

describe("createChangeRequest", () => {
  it("POSTs the whole form and returns the saved change", async () => {
    const { request, fetch } = clientWith(json(201, API_CHANGE_PROPOSED));
    const form = validForm({ affected_documents: [DELIVERABLE_PLANS.id] });
    const result = await createChangeRequest("PRY-2026-001", form, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(PATH);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual(form);
    expect(result).toEqual(API_CHANGE_PROPOSED);
  });

  it("422 invalid_field keeps the server message and the field", async () => {
    const message = "El campo «Impacto en el alcance» no es válido: la descripción es obligatoria si el área está marcada.";
    const { request } = clientWith(failure(422, "invalid_field", message, { field: "impact.scope" }));
    const error = await createChangeRequest("PRY-2026-001", validForm(), request).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "invalid_field", field: "impact.scope", message });
  });

  it("a response that is not a change is invalid_change_requests_response", async () => {
    const { request } = clientWith(json(201, { ok: true }));
    const error = await createChangeRequest("PRY-2026-001", validForm(), request).catch((e) => e);
    expect(error).toMatchObject({ code: "invalid_change_requests_response", message: INVALID });
  });
});

describe("editChangeRequest", () => {
  it("PATCHes only the given fields and returns the saved change", async () => {
    const { request, fetch } = clientWith(json(200, { ...API_CHANGE_PROPOSED, origin: "Otro origen (ejemplo)" }));
    const result = await editChangeRequest("PRY-2026-001", ID, { origin: "Otro origen (ejemplo)" }, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${PATH}/${ID}`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ origin: "Otro origen (ejemplo)" });
    expect(result.origin).toBe("Otro origen (ejemplo)");
  });

  it("encodes the change id", async () => {
    const { request, fetch } = clientWith(json(200, API_CHANGE_PROPOSED));
    await editChangeRequest("PRY-2026-001", "A/B", { origin: "X" }, request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe(`${PATH}/A%2FB`);
  });

  it("409 change_request_locked is an ApiError", async () => {
    const message = "El cambio está «Aprobado»: ya no se puede modificar.";
    const { request } = clientWith(failure(409, "change_request_locked", message, { status: "approved" }));
    const error = await editChangeRequest("PRY-2026-001", ID, { origin: "X" }, request).catch((e) => e);
    expect(error).toMatchObject({ status: 409, code: "change_request_locked", message });
  });

  it("404 change_request_not_found is an ApiError", async () => {
    const { request } = clientWith(failure(404, "change_request_not_found", "No existe el cambio indicado en este proyecto."));
    const error = await editChangeRequest("PRY-2026-001", ID, { origin: "X" }, request).catch((e) => e);
    expect(error).toMatchObject({ status: 404, code: "change_request_not_found" });
  });
});

describe("transitionChangeRequest", () => {
  it("POSTs only the action for analyze and implement", async () => {
    const { request, fetch } = clientWith(json(200, API_CHANGE_ANALYZED));
    const result = await transitionChangeRequest("PRY-2026-001", ID, "analyze", undefined, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${PATH}/${ID}/transitions`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ action: "analyze" });
    expect(result.status).toBe("analyzed");
  });

  it("POSTs the promoter's decision date and medium with approve", async () => {
    const { request, fetch } = clientWith(json(200, API_CHANGE_APPROVED));
    await transitionChangeRequest(
      "PRY-2026-001",
      ID,
      "approve",
      { decision_date: "2026-12-10", decision_medium: "meeting" },
      request,
    );
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
      action: "approve",
      decision_date: "2026-12-10",
      decision_medium: "meeting",
    });
  });

  it.each([
    [403, "forbidden", "No tienes permiso para esta acción sobre el cambio. Pueden hacerlo: Director de proyecto."],
    [409, "invalid_transition", "No se puede implantar un cambio en estado «Rechazado»: esa transición no está permitida."],
  ])("%s %s is an ApiError with the Spanish message", async (status, code, message) => {
    const { request } = clientWith(failure(status, code, message));
    const error = await transitionChangeRequest("PRY-2026-001", ID, "implement", undefined, request).catch((e) => e);
    expect(error).toMatchObject({ status, code, message });
  });
});

describe("fetchDeliverableOptions", () => {
  it("GETs the project's deliverables and keeps their id and name", async () => {
    const body = [{ id: DELIVERABLE_PLANS.id, name: DELIVERABLE_PLANS.name, status: "draft", version: 1, phase: 3 }];
    const { request, fetch } = clientWith(json(200, body));
    const result = await fetchDeliverableOptions("PRY-2026-001", request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/PRY-2026-001/deliverables");
    expect(result).toEqual([DELIVERABLE_PLANS]);
  });

  it("a body that is not a list of {id, name} is invalid_deliverables_response", async () => {
    const { request } = clientWith(json(200, [{ id: 1 }]));
    const error = await fetchDeliverableOptions("PRY-2026-001", request).catch((e) => e);
    expect(error).toMatchObject({
      status: 200,
      code: "invalid_deliverables_response",
      message: "La respuesta de los entregables no es válida. Inténtalo de nuevo.",
    });
  });
});

describe("forms", () => {
  it("an empty form has every field empty and no area marked", () => {
    expect(emptyChangeRequestForm()).toEqual({
      origin: "",
      cause: "",
      description: "",
      impact: NO_IMPACT,
      options: [],
      recommendation: "",
      decision: "",
      affected_documents: [],
    });
  });

  it("formOf keeps only the eight form fields of a change", () => {
    expect(formOf(API_CHANGE_PROPOSED)).toEqual({
      origin: API_CHANGE_PROPOSED.origin,
      cause: API_CHANGE_PROPOSED.cause,
      description: API_CHANGE_PROPOSED.description,
      impact: API_CHANGE_PROPOSED.impact,
      options: API_CHANGE_PROPOSED.options,
      recommendation: API_CHANGE_PROPOSED.recommendation,
      decision: API_CHANGE_PROPOSED.decision,
      affected_documents: API_CHANGE_PROPOSED.affected_documents,
    });
  });
});

describe("client validation (mirror of the server)", () => {
  it("a complete form is valid", () => {
    expect(validateChangeRequestForm(validForm())).toEqual({});
    expect(validateChangeRequestForm(validForm({ affected_documents: [DELIVERABLE_PLANS.id, "https://ejemplo.example/a"] }))).toEqual({});
  });

  it("origin, cause, description and recommendation are required (blank counts as empty)", () => {
    const errors = validateChangeRequestForm(validForm({ origin: "", cause: "  ", description: "", recommendation: " " }));
    expect(errors).toEqual({
      origin: "El origen es obligatorio.",
      cause: "La causa es obligatoria.",
      description: "La descripción es obligatoria.",
      recommendation: "La recomendación es obligatoria.",
    });
  });

  it("a marked area needs its description; an unmarked one does not", () => {
    const impact = { ...NO_IMPACT, design: { applies: true, description: "  " }, regulation: { applies: false, description: "" } };
    expect(validateChangeRequestForm(validForm({ impact }))).toEqual({
      "impact.design": "Describe el impacto en el diseño.",
    });
  });

  it("texts over 5000 characters are rejected", () => {
    const errors = validateChangeRequestForm(validForm({ cause: "x".repeat(5001), decision: "y".repeat(5001) }));
    expect(errors.cause).toMatch(/5000/);
    expect(errors.decision).toMatch(/5000/);
  });

  it("unstorable characters are rejected", () => {
    expect(validateChangeRequestForm(validForm({ origin: "a\u0000b" })).origin).toMatch(/caracteres no válidos/);
  });

  it("at most 20 options and 20 documents (blank entries do not count)", () => {
    expect(validateChangeRequestForm(validForm({ options: [...Array(20).fill("x"), "  "] }))).toEqual({});
    expect(validateChangeRequestForm(validForm({ options: Array(21).fill("x") })).options).toMatch(/20/);
    const links = Array.from({ length: 21 }, (_, i) => `https://ejemplo.example/${i}`);
    expect(validateChangeRequestForm(validForm({ affected_documents: links })).affected_documents).toMatch(/20/);
  });

  it.each(["carpeta compartida", "ftp://ejemplo.example/a", "javascript:alert(1)", "D0000000-0000-4000-8000-00000000000A"])(
    "the affected document %j is neither a web link nor a deliverable",
    (document) => {
      expect(validateChangeRequestForm(validForm({ affected_documents: [document] })).affected_documents).toBe(
        "Cada documento debe ser un enlace http:// o https:// o un entregable del proyecto.",
      );
    },
  );

  it("recognises web links and deliverable ids like the server", () => {
    expect(isWebLink("https://ejemplo.example/a")).toBe(true);
    expect(isWebLink("http://ejemplo.example")).toBe(true);
    expect(isWebLink("https://")).toBe(false);
    expect(isWebLink("ejemplo.example")).toBe(false);
    expect(isDeliverableId(DELIVERABLE_PLANS.id)).toBe(true);
    expect(isDeliverableId(DELIVERABLE_PLANS.id.toUpperCase().replace("D", "A"))).toBe(false);
    expect(isDeliverableId("DLV-EJ-001")).toBe(false);
  });

  // Tester (RGB-38 front): the browser's URL parser drops extra slashes (`https:///x` -> host `x`), Python's urlsplit
  // finds no host there and the server answers 422; the client must reject them as well.
  it.each(["https:///x", "http:////ejemplo.example", "https:/ejemplo.example", "http:\\\\ejemplo.example"])(
    "%j has no host for the server, so it is not a web link",
    (link) => {
      expect(isWebLink(link)).toBe(false);
      expect(validateChangeRequestForm(validForm({ affected_documents: [link] })).affected_documents).toBe(
        "Cada documento debe ser un enlace http:// o https:// o un entregable del proyecto.",
      );
    },
  );

  describe("promoter's decision", () => {
    it("a date and a medium are valid", () => {
      expect(validateDecision({ decision_date: "2026-12-10", decision_medium: "email" })).toEqual({});
    });

    it("both are required", () => {
      expect(validateDecision({ decision_date: "", decision_medium: "" })).toEqual({
        decision_date: "La fecha de la decisión es obligatoria.",
        decision_medium: "El medio de la decisión es obligatorio.",
      });
    });

    it.each(["1999-12-31", "2101-01-01"])("%s is outside 2000-2100", (date) => {
      expect(validateDecision({ decision_date: date, decision_medium: "email" }).decision_date).toMatch(/2000.*2100/);
    });

    it.each(["10/12/2026", "2026-02-30"])("%s is not a real AAAA-MM-DD date", (date) => {
      expect(validateDecision({ decision_date: date, decision_medium: "email" }).decision_date).toEqual(expect.any(String));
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
      return { ok: true, status: 200, text: async () => JSON.stringify([API_CHANGE_PROPOSED]) };
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = original;
  });

  it("an unknown sample is 404 project_not_found", async () => {
    const error = await createSampleChangeRequestsApi().list("PRY-NOPE").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "project_not_found" });
  });

  it("PRY-EJ-001 (editing team) has a proposed, an analyzed, an approved and a rejected change", async () => {
    const list = await createSampleChangeRequestsApi().list("PRY-EJ-001");
    expect(list.map((c) => c.status)).toEqual(["proposed", "analyzed", "approved", "rejected"]);
    const byStatus = Object.fromEntries(list.map((c) => [c.status, c]));
    expect(byStatus.proposed.permissions).toEqual({ can_edit: true, actions: ["analyze"] });
    expect(byStatus.analyzed.permissions).toEqual({ can_edit: true, actions: [] });
    expect(byStatus.approved.permissions).toEqual({ can_edit: false, actions: ["implement"] });
    expect(byStatus.rejected.permissions).toEqual({ can_edit: false, actions: [] });
    expect(byStatus.approved).toMatchObject({ decision_date: expect.any(String), decision_medium: expect.any(String) });
  });

  it("PRY-EJ-003 (project director) shows the five states and may decide the analyzed one", async () => {
    const list = await createSampleChangeRequestsApi().list("PRY-EJ-003");
    expect(new Set(list.map((c) => c.status))).toEqual(new Set(CHANGE_STATUSES));
    expect(list.find((c) => c.status === "analyzed")!.permissions.actions).toEqual(["approve", "reject"]);
  });

  it("PRY-EJ-002 has no changes", async () => {
    expect(await createSampleChangeRequestsApi().list("PRY-EJ-002")).toEqual([]);
  });

  it("the samples' deliverables are UUIDs, and the affected documents name them or web links", async () => {
    const api = createSampleChangeRequestsApi();
    const deliverables = await api.deliverables("PRY-EJ-001");
    expect(deliverables.length).toBeGreaterThan(0);
    expect(deliverables.every((d) => isDeliverableId(d.id) && d.name.length > 0)).toBe(true);
    const ids = new Set(deliverables.map((d) => d.id));
    for (const change of await api.list("PRY-EJ-001")) {
      for (const document of change.affected_documents) expect(ids.has(document) || isWebLink(document)).toBe(true);
    }
  });

  it("creating validates like the server and adds a version 1 proposal", async () => {
    const api = createSampleChangeRequestsApi();
    await expect(api.create("PRY-EJ-001", validForm({ origin: " " }))).rejects.toMatchObject({
      status: 422,
      code: "invalid_field",
      field: "origin",
    });
    await expect(
      api.create("PRY-EJ-001", validForm({ impact: { ...NO_IMPACT, schedule: { applies: true, description: "" } } })),
    ).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "impact.schedule" });
    await expect(
      api.create("PRY-EJ-001", validForm({ affected_documents: ["d0000000-0000-4000-8000-0000000000ff"] })),
    ).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "affected_documents" });
    const created = await api.create("PRY-EJ-001", validForm({ options: ["Una (ejemplo)", "  "] }));
    expect(created).toMatchObject({ status: "proposed", version: 1, decision_date: null, decision_medium: null, decided_by: null });
    expect(created.options).toEqual(["Una (ejemplo)"]);
    expect(created.permissions).toEqual({ can_edit: true, actions: ["analyze"] });
    expect((await api.list("PRY-EJ-001")).map((c) => c.id)).toContain(created.id);
  });

  it("editing changes the given fields of an open change and keeps its version", async () => {
    const api = createSampleChangeRequestsApi();
    const proposed = (await api.list("PRY-EJ-001")).find((c) => c.status === "proposed")!;
    const edited = await api.edit("PRY-EJ-001", proposed.id, { origin: "Origen corregido (ejemplo)" });
    expect(edited).toMatchObject({ origin: "Origen corregido (ejemplo)", version: proposed.version, cause: proposed.cause });
    expect((await api.list("PRY-EJ-001")).find((c) => c.id === proposed.id)).toEqual(edited);
  });

  it("a decided change is locked (409 change_request_locked)", async () => {
    const api = createSampleChangeRequestsApi();
    const approved = (await api.list("PRY-EJ-001")).find((c) => c.status === "approved")!;
    await expect(api.edit("PRY-EJ-001", approved.id, { origin: "X" })).rejects.toMatchObject({
      status: 409,
      code: "change_request_locked",
    });
  });

  it("an unknown change is 404 change_request_not_found", async () => {
    await expect(createSampleChangeRequestsApi().edit("PRY-EJ-001", "nope", { origin: "X" })).rejects.toMatchObject({
      status: 404,
      code: "change_request_not_found",
    });
  });

  it("analyzing moves to analyzed and raises the version", async () => {
    const api = createSampleChangeRequestsApi();
    const proposed = (await api.list("PRY-EJ-001")).find((c) => c.status === "proposed")!;
    const analyzed = await api.transition("PRY-EJ-001", proposed.id, "analyze");
    expect(analyzed).toMatchObject({ status: "analyzed", version: proposed.version + 1 });
    expect(analyzed.permissions).toEqual({ can_edit: true, actions: [] });
  });

  it("the editing team cannot record the promoter's decision (403 forbidden)", async () => {
    const api = createSampleChangeRequestsApi();
    const analyzed = (await api.list("PRY-EJ-001")).find((c) => c.status === "analyzed")!;
    await expect(
      api.transition("PRY-EJ-001", analyzed.id, "approve", { decision_date: "2026-12-10", decision_medium: "email" }),
    ).rejects.toMatchObject({ status: 403, code: "forbidden" });
  });

  it("the project director must give the date and the medium (422), then the change is approved and locked", async () => {
    const api = createSampleChangeRequestsApi();
    const analyzed = (await api.list("PRY-EJ-003")).find((c) => c.status === "analyzed")!;
    await expect(api.transition("PRY-EJ-003", analyzed.id, "approve")).rejects.toMatchObject({
      status: 422,
      code: "invalid_field",
      field: "decision_date",
    });
    await expect(
      api.transition("PRY-EJ-003", analyzed.id, "approve", { decision_date: "2026-12-10", decision_medium: "fax" as never }),
    ).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "decision_medium" });
    const approved = await api.transition("PRY-EJ-003", analyzed.id, "approve", {
      decision_date: "2026-12-10",
      decision_medium: "signature",
    });
    expect(approved).toMatchObject({
      status: "approved",
      version: analyzed.version + 1,
      decision_date: "2026-12-10",
      decision_medium: "signature",
      decided_by: expect.any(String),
    });
    expect(approved.permissions).toEqual({ can_edit: false, actions: ["implement"] });
  });

  it("a rejected change is never implemented (409 invalid_transition)", async () => {
    const api = createSampleChangeRequestsApi();
    const rejected = (await api.list("PRY-EJ-001")).find((c) => c.status === "rejected")!;
    await expect(api.transition("PRY-EJ-001", rejected.id, "implement")).rejects.toMatchObject({
      status: 409,
      code: "invalid_transition",
    });
  });

  it("each simulated API keeps its own state", async () => {
    const first = createSampleChangeRequestsApi();
    const proposed = (await first.list("PRY-EJ-001"))[0];
    await first.edit("PRY-EJ-001", proposed.id, { origin: "Solo en esta instancia (ejemplo)" });
    expect((await createSampleChangeRequestsApi().list("PRY-EJ-001"))[0].origin).not.toBe("Solo en esta instancia (ejemplo)");
  });

  it("the simulated API never touches the network", async () => {
    const api = createSampleChangeRequestsApi();
    const proposed = (await api.list("PRY-EJ-001"))[0];
    await api.edit("PRY-EJ-001", proposed.id, { origin: "X (ejemplo)" });
    await api.create("PRY-EJ-001", validForm());
    await api.transition("PRY-EJ-001", proposed.id, "analyze");
    await api.deliverables("PRY-EJ-001");
    expect(calls).toEqual([]);
  });

  it("changeRequestsApiFor: a PRY-EJ sample never touches the network; a real project goes through the API", async () => {
    await changeRequestsApiFor("PRY-EJ-001").list("PRY-EJ-001");
    expect(calls).toEqual([]);
    await changeRequestsApiFor("PRY-2026-001").list("PRY-2026-001");
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/api\/projects\/PRY-2026-001\/change-requests$/);
  });

  it("createChangeRequestsApi uses the given request", async () => {
    const fetch = jest.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "GET" && String(url).endsWith("/deliverables")) return json(200, [DELIVERABLE_PLANS]);
      return init?.method === "GET" ? json(200, [API_CHANGE_PROPOSED]) : json(200, API_CHANGE_PROPOSED);
    });
    const request = createApiClient({ baseUrl: "http://api", fetch }).request;
    const api = createChangeRequestsApi(request);
    await api.list("PRY-2026-001");
    await api.create("PRY-2026-001", validForm());
    await api.edit("PRY-2026-001", ID, { origin: "Y" });
    await api.transition("PRY-2026-001", ID, "reject", { decision_date: "2026-12-10", decision_medium: "other" });
    await api.deliverables("PRY-2026-001");
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init?.method])).toEqual([
      [PATH, "GET"],
      [PATH, "POST"],
      [`${PATH}/${ID}`, "PATCH"],
      [`${PATH}/${ID}/transitions`, "POST"],
      ["/api/projects/PRY-2026-001/deliverables", "GET"],
    ]);
    expect(JSON.parse(fetch.mock.calls[3][1]!.body as string)).toEqual({
      action: "reject",
      decision_date: "2026-12-10",
      decision_medium: "other",
    });
  });
});
