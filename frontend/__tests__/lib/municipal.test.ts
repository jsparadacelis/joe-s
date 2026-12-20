/**
 * RGB-37 contract of `@/lib/municipal` (client of `/api/projects/{code}/municipal`, see
 * `backend/app/api/municipal_routes.py`):
 *
 *   Types: MunicipalStatus ("presented" | "requirement" | "corrected" | "granted"), RequirementStatus ("open" |
 *   "corrected"), MunicipalAction ("require" | "grant" | "correct" | "toggle_task"), RequirementTask {id, description,
 *   done}, Requirement {id, description, received_on, due_on, status, completed_on, issued_deliverable_id,
 *   issued_version, correction_deliverable_id, correction_version, tasks}, MunicipalProcedure {id, status, presented_on,
 *   granted_on, license_conditions, version, requirements, permissions: {can_edit_project, actions}},
 *   MunicipalReading {procedure: MunicipalProcedure | null, can_present}, RequirementInput {description, received_on,
 *   due_on, tasks, deliverable_id?}.
 *
 *   HTTP (request defaults to `@/lib/api`'s; code and ids go through encodeURIComponent; ApiError propagates untouched):
 *     fetchMunicipalProcedure(code, request?)                              GET   .../municipal
 *     presentProcedure(code, expectedResumption, request?)                 POST  .../municipal                 {expected_resumption}
 *     registerRequirement(code, input, request?)                           POST  .../municipal/requirements    input
 *     toggleRequirementTask(code, requirementId, taskId, done, request?)   PATCH .../requirements/{r}/tasks/{t} {done}
 *     correctRequirement(code, requirementId, expectedResumption, request?) POST .../requirements/{r}/correct {expected_resumption}
 *     grantLicense(code, conditions, request?)                             POST  .../municipal/license         {conditions}
 *   A body off the contract is ApiError(200, "invalid_municipal_response", «La respuesta del trámite municipal no es
 *   válida. Inténtalo de nuevo.»).
 *
 *   Rules and texts: STATUS_LABELS, REQUIREMENT_STATUS_LABELS, EDIT_REASON, PRESENT_UNAVAILABLE,
 *   openRequirement(procedure), pendingTasks(requirement), correctReason(procedure, requirement), deadlineLabel(due,
 *   today), splitLines(text), addDays(iso, days), formatDate(iso).
 *   Client validation (mirror of the server, Spanish message or null): validateExpectedResumption(draft, today),
 *   validateRequirementDescription, validateReceivedOn, validateDueOn(draft, receivedOn), validateTaskLines,
 *   validateConditionLines.
 *
 *   API the screen talks to: MunicipalApi {get, present, require, toggleTask, correct, grant}; createMunicipalApi
 *   (HTTP); createSampleMunicipalApi({today?}) for the PRY-EJ samples (in memory, never the network);
 *   municipalApiFor(code). PRY-EJ-006 (phase 4) starts without procedure and the sample person may present it, with
 *   the issued deliverables DLV-EJ-006-1 «Proyecto básico (ejemplo)» v1 and DLV-EJ-006-2. PRY-EJ-005 has a granted
 *   license with one corrected requirement. Other samples: no procedure and nothing to present (not in phase 4).
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  EDIT_REASON,
  PRESENT_UNAVAILABLE,
  REQUIREMENT_STATUS_LABELS,
  STATUS_LABELS,
  addDays,
  correctReason,
  correctRequirement,
  createMunicipalApi,
  createSampleMunicipalApi,
  deadlineLabel,
  fetchMunicipalProcedure,
  formatDate,
  grantLicense,
  municipalApiFor,
  openRequirement,
  pendingTasks,
  presentProcedure,
  registerRequirement,
  splitLines,
  toggleRequirementTask,
  validateConditionLines,
  validateDueOn,
  validateExpectedResumption,
  validateReceivedOn,
  validateRequirementDescription,
  validateTaskLines,
} from "@/lib/municipal";
import { API_CORRECTED, API_GRANTED, API_PRESENTED, API_REQUIREMENT, READ_ONLY, procedure, requirement } from "../helpers/municipal-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const MUNICIPAL = "/api/projects/PRY-2026-001/municipal";
const INVALID = "La respuesta del trámite municipal no es válida. Inténtalo de nuevo.";
const TODAY = "2026-12-16";

describe("Spanish labels and rules", () => {
  it("names the statuses of the procedure and of a requirement", () => {
    expect(STATUS_LABELS).toEqual({
      presented: "Presentado",
      requirement: "Requerimiento abierto",
      corrected: "Subsanado",
      granted: "Licencia concedida",
    });
    expect(REQUIREMENT_STATUS_LABELS).toEqual({ open: "Abierto", corrected: "Subsanado" });
  });

  it("says who may act", () => {
    expect(EDIT_REASON).toBe("Solo el equipo que edita el proyecto puede registrar el trámite municipal.");
    expect(PRESENT_UNAVAILABLE).toBe(
      "Solo el equipo que edita el proyecto puede presentar el trámite, y solo en la fase 4 · Proyecto básico.",
    );
  });

  it("finds the open requirement and counts its pending tasks", () => {
    expect(openRequirement(API_REQUIREMENT)).toEqual(API_REQUIREMENT.requirements[0]);
    expect(openRequirement(API_CORRECTED)).toBeNull();
    expect(pendingTasks(requirement())).toBe(1);
    expect(pendingTasks(API_CORRECTED.requirements[0])).toBe(0);
  });

  it("explains why the correction cannot be presented yet", () => {
    expect(correctReason(API_REQUIREMENT, requirement())).toBe("Marca todas las tareas como hechas antes de subsanar (falta 1).");
    const three = requirement({ tasks: [1, 2, 3].map((n) => ({ id: `T${n}`, description: `Tarea ${n}`, done: false })) });
    expect(correctReason(API_REQUIREMENT, three)).toBe("Marca todas las tareas como hechas antes de subsanar (faltan 3).");
    const done = requirement({ tasks: requirement().tasks.map((t) => ({ ...t, done: true })) });
    expect(correctReason(API_REQUIREMENT, done)).toBeNull();
    expect(correctReason({ ...API_REQUIREMENT, permissions: READ_ONLY }, done)).toBe(EDIT_REASON);
  });

  it("tells how long is left until the deadline", () => {
    expect(deadlineLabel("2026-12-26", TODAY)).toBe("Quedan 10 días");
    expect(deadlineLabel("2026-12-17", TODAY)).toBe("Queda 1 día");
    expect(deadlineLabel(TODAY, TODAY)).toBe("Vence hoy");
    expect(deadlineLabel("2026-12-15", TODAY)).toBe("Venció hace 1 día");
    expect(deadlineLabel("2026-12-01", TODAY)).toBe("Venció hace 15 días");
  });

  it("splits lines, adds days and formats dates", () => {
    expect(splitLines("  uno \n\n dos\r\n  \ntres ")).toEqual(["uno", "dos", "tres"]);
    expect(addDays("2026-12-16", 30)).toBe("2027-01-15");
    expect(addDays("2027-02-27", 2)).toBe("2027-03-01");
    expect(formatDate("2027-01-09")).toBe("09/01/2027");
  });
});

describe("client validation", () => {
  it("the expected response date is required, real and not before today", () => {
    expect(validateExpectedResumption("", TODAY)).toBe("Indica la fecha prevista de respuesta.");
    expect(validateExpectedResumption("16/12/2026", TODAY)).toBe("La fecha debe tener el formato AAAA-MM-DD.");
    expect(validateExpectedResumption("2027-02-30", TODAY)).toBe("La fecha no existe.");
    expect(validateExpectedResumption("2026-12-15", TODAY)).toBe("La fecha prevista no puede ser anterior a hoy.");
    expect(validateExpectedResumption(TODAY, TODAY)).toBeNull();
  });

  it("the requirement needs a description, dates in order and at least one task", () => {
    expect(validateRequirementDescription(" ")).toBe("Describe lo que pide el ayuntamiento.");
    expect(validateRequirementDescription("x".repeat(2001))).toBe("Admite como máximo 2000 caracteres.");
    expect(validateRequirementDescription("x".repeat(2000))).toBeNull();
    expect(validateReceivedOn("")).toBe("Indica la fecha de recepción.");
    expect(validateReceivedOn("2026-12-10")).toBeNull();
    expect(validateDueOn("", "2026-12-10")).toBe("Indica el plazo de subsanación.");
    expect(validateDueOn("2026-12-09", "2026-12-10")).toBe("El plazo no puede ser anterior a la fecha de recepción.");
    expect(validateDueOn("2026-12-10", "2026-12-10")).toBeNull();
    expect(validateTaskLines(" \n ")).toBe("Añade al menos una tarea (una por línea).");
    expect(validateTaskLines(`ok\n${"x".repeat(501)}`)).toBe("Cada tarea admite como máximo 500 caracteres.");
    expect(validateTaskLines("Memoria\nPlano")).toBeNull();
  });

  it("the license needs at least one condition", () => {
    expect(validateConditionLines("")).toBe("Añade al menos una condición (una por línea).");
    expect(validateConditionLines("x".repeat(1001))).toBe("Cada condición admite como máximo 1000 caracteres.");
    expect(validateConditionLines("Fianza")).toBeNull();
  });
});

describe("municipal procedure over HTTP", () => {
  it("fetchMunicipalProcedure GETs the procedure and whether it may be presented", async () => {
    const { request, fetch } = clientWith(json(200, { procedure: API_REQUIREMENT, can_present: false }));
    expect(await fetchMunicipalProcedure("PRY-2026-001", request)).toEqual({ procedure: API_REQUIREMENT, can_present: false });
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(MUNICIPAL);
    expect(init.method).toBe("GET");
  });

  it("accepts a project without procedure", async () => {
    const { request } = clientWith(json(200, { procedure: null, can_present: true }));
    expect(await fetchMunicipalProcedure("PRY-2026-001", request)).toEqual({ procedure: null, can_present: true });
  });

  it.each([
    ["not an object", []],
    ["no can_present", { procedure: null }],
    ["a bad status", { procedure: { ...API_PRESENTED, status: "archived" }, can_present: false }],
    ["a bad task", { procedure: { ...API_REQUIREMENT, requirements: [requirement({ tasks: [{ id: "x" }] as never })] }, can_present: false }],
    ["bad permissions", { procedure: { ...API_PRESENTED, permissions: { can_edit_project: true, actions: ["fly"] } }, can_present: false }],
    ["a bad expected answer", { procedure: { ...API_PRESENTED, expected_answer: 15 }, can_present: false }],
    ["no expected answer", { procedure: { ...API_PRESENTED, expected_answer: undefined }, can_present: false }],
  ])("rejects a reading with %s", async (_, body) => {
    const { request } = clientWith(json(200, body));
    await expect(fetchMunicipalProcedure("PRY-2026-001", request)).rejects.toEqual(new ApiError(200, "invalid_municipal_response", INVALID));
  });

  it("presentProcedure POSTs the expected response date", async () => {
    const { request, fetch } = clientWith(json(201, API_PRESENTED));
    expect(await presentProcedure("PRY-2026-001", "2027-01-15", request)).toEqual(API_PRESENTED);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(MUNICIPAL);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ expected_resumption: "2027-01-15" });
  });

  it("registerRequirement POSTs the input to /requirements", async () => {
    const { request, fetch } = clientWith(json(201, API_REQUIREMENT));
    const input = { description: "Accesibilidad", received_on: "2026-12-10", due_on: "2027-01-09", tasks: ["Memoria"], deliverable_id: "DLV-1" };
    expect(await registerRequirement("PRY-2026-001", input, request)).toEqual(API_REQUIREMENT);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${MUNICIPAL}/requirements`);
    expect(JSON.parse(init.body)).toEqual(input);
  });

  it("toggleRequirementTask PATCHes the done flag, with the ids encoded", async () => {
    const { request, fetch } = clientWith(json(200, API_REQUIREMENT));
    await toggleRequirementTask("A/B", "R 1", "T/1", true, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe("/api/projects/A%2FB/municipal/requirements/R%201/tasks/T%2F1");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ done: true });
  });

  it("correctRequirement POSTs the expected response date to /correct", async () => {
    const { request, fetch } = clientWith(json(200, API_CORRECTED));
    expect(await correctRequirement("PRY-2026-001", "REQ-EJ-001", "2027-02-01", request)).toEqual(API_CORRECTED);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${MUNICIPAL}/requirements/REQ-EJ-001/correct`);
    expect(JSON.parse(init.body)).toEqual({ expected_resumption: "2027-02-01" });
  });

  it("grantLicense POSTs the conditions to /license", async () => {
    const { request, fetch } = clientWith(json(200, API_GRANTED));
    expect(await grantLicense("PRY-2026-001", ["Fianza"], request)).toEqual(API_GRANTED);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${MUNICIPAL}/license`);
    expect(JSON.parse(init.body)).toEqual({ conditions: ["Fianza"] });
  });

  it("a write answering off the contract is rejected", async () => {
    const { request } = clientWith(json(200, { status: "granted" }));
    await expect(grantLicense("PRY-2026-001", ["Fianza"], request)).rejects.toEqual(new ApiError(200, "invalid_municipal_response", INVALID));
  });

  it("the server's errors propagate untouched", async () => {
    const { request } = clientWith(json(409, { detail: { code: "pending_tasks", message: "Faltan tareas.", pending: 1 } }));
    await expect(correctRequirement("PRY-2026-001", "R", "2027-01-01", request)).rejects.toMatchObject({
      status: 409,
      code: "pending_tasks",
      message: "Faltan tareas.",
    });
  });

  it("createMunicipalApi wires each call to the HTTP functions", async () => {
    const { request, fetch } = clientWith(json(200, { procedure: null, can_present: false }));
    await createMunicipalApi(request).get("PRY-2026-001");
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe(MUNICIPAL);
  });
});

describe("simulated API of the PRY-EJ samples", () => {
  const SAMPLE = "PRY-EJ-006";

  it("municipalApiFor uses the samples without the network and HTTP otherwise", async () => {
    const original = globalThis.fetch;
    const fetch = jest.fn();
    globalThis.fetch = fetch as unknown as typeof globalThis.fetch;
    try {
      expect(await municipalApiFor(SAMPLE).get(SAMPLE)).toEqual({ procedure: null, can_present: true });
      expect(fetch).not.toHaveBeenCalled();
    } finally {
      globalThis.fetch = original;
    }
  });

  it("walks a whole procedure in PRY-EJ-006", async () => {
    const api = createSampleMunicipalApi({ today: TODAY });

    const presented = await api.present(SAMPLE, "2027-01-15");
    expect(presented).toMatchObject({ status: "presented", presented_on: TODAY, version: 1, requirements: [], expected_answer: "2027-01-15" });
    expect(presented.permissions).toEqual({ can_edit_project: true, actions: ["require", "grant"] });
    expect(await api.get(SAMPLE)).toEqual({ procedure: presented, can_present: false });

    const required = await api.require(SAMPLE, {
      description: "Accesibilidad (ejemplo)",
      received_on: "2026-12-16",
      due_on: "2027-01-15",
      tasks: [" Memoria ", "Plano"],
    });
    expect(required.status).toBe("requirement");
    expect(required.expected_answer).toBeNull();
    expect(required.permissions.actions).toEqual(["correct", "toggle_task"]);
    const [open] = required.requirements;
    expect(open).toMatchObject({
      status: "open",
      issued_deliverable_id: "DLV-EJ-006-1",
      issued_version: 1,
      correction_deliverable_id: "DLV-EJ-006-1",
      correction_version: 2,
    });
    expect(open.tasks.map((t) => [t.description, t.done])).toEqual([
      ["Memoria", false],
      ["Plano", false],
    ]);

    await expect(api.correct(SAMPLE, open.id, "2027-02-01")).rejects.toMatchObject({ status: 409, code: "pending_tasks" });
    for (const task of open.tasks) await api.toggleTask(SAMPLE, open.id, task.id, true);
    const corrected = await api.correct(SAMPLE, open.id, "2027-02-01");
    expect(corrected).toMatchObject({ status: "corrected", version: 5, expected_answer: "2027-02-01" });
    expect(corrected.requirements[0]).toMatchObject({ status: "corrected", completed_on: TODAY });

    // The first issued deliverable is now being corrected: the next requirement takes the other one.
    const second = await api.require(SAMPLE, { description: "Otra (ejemplo)", received_on: TODAY, due_on: TODAY, tasks: ["Una"] });
    expect(second.requirements[1].issued_deliverable_id).toBe("DLV-EJ-006-2");
    expect(second.requirements[1].correction_version).toBe(3);
    await expect(api.grant(SAMPLE, ["Fianza"])).rejects.toMatchObject({ status: 409, code: "invalid_transition" });
  });

  it("grants the license from presented with its conditions", async () => {
    const api = createSampleMunicipalApi({ today: TODAY });
    await api.present(SAMPLE, TODAY);
    const granted = await api.grant(SAMPLE, [" Fianza ", "Plazo"]);
    expect(granted).toMatchObject({ status: "granted", granted_on: TODAY, license_conditions: ["Fianza", "Plazo"], expected_answer: null });
    expect(granted.permissions.actions).toEqual([]);
  });

  it("mirrors the server's rejections", async () => {
    const api = createSampleMunicipalApi({ today: TODAY });
    await expect(api.present(SAMPLE, "2026-12-15")).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "expected_resumption" });
    await expect(api.require(SAMPLE, { description: "x", received_on: TODAY, due_on: TODAY, tasks: ["x"] })).rejects.toMatchObject({
      status: 404,
      code: "procedure_not_found",
    });
    await api.present(SAMPLE, TODAY);
    await expect(api.present(SAMPLE, TODAY)).rejects.toMatchObject({ status: 409, code: "already_presented" });
    await expect(api.require(SAMPLE, { description: "x", received_on: TODAY, due_on: "2026-12-01", tasks: ["x"] })).rejects.toMatchObject({
      status: 422,
      field: "due_on",
    });
    await expect(api.require(SAMPLE, { description: "x", received_on: TODAY, due_on: TODAY, tasks: [] })).rejects.toMatchObject({
      status: 422,
      field: "tasks",
    });
    await expect(
      api.require(SAMPLE, { description: "x", received_on: TODAY, due_on: TODAY, tasks: ["x"], deliverable_id: "DLV-EJ-006-9" }),
    ).rejects.toMatchObject({ status: 409, code: "issued_deliverable_missing" });
    await expect(api.grant(SAMPLE, [])).rejects.toMatchObject({ status: 422, field: "conditions" });
    await expect(api.get("PRY-0000-000")).rejects.toMatchObject({ status: 404, code: "project_not_found" });
  });

  it("outside phase 4 nothing may be presented", async () => {
    const api = createSampleMunicipalApi({ today: TODAY });
    expect(await api.get("PRY-EJ-001")).toEqual({ procedure: null, can_present: false });
    await expect(api.present("PRY-EJ-001", TODAY)).rejects.toMatchObject({ status: 409, code: "not_in_phase_four" });
  });

  it("PRY-EJ-005 shows a granted license with its corrected requirement", async () => {
    const { procedure: granted, can_present } = await createSampleMunicipalApi({ today: TODAY }).get("PRY-EJ-005");
    expect(can_present).toBe(false);
    expect(granted).toMatchObject({ status: "granted", permissions: { can_edit_project: false, actions: [] } });
    expect(granted?.license_conditions.length).toBeGreaterThan(0);
    expect(granted?.requirements.map((r) => r.status)).toEqual(["corrected"]);
  });

  it("each sample API starts fresh", async () => {
    await createSampleMunicipalApi({ today: TODAY }).present(SAMPLE, TODAY);
    expect((await createSampleMunicipalApi({ today: TODAY }).get(SAMPLE)).procedure).toBeNull();
  });

  it("a requirement fixture with the editor permissions has the server's actions", () => {
    expect(procedure({ status: "requirement" }).permissions.actions).toEqual(["correct", "toggle_task"]);
  });
});

describe("today is the studio's calendar day (Europe/Madrid)", () => {
  afterEach(() => jest.useRealTimers());

  it("just after Madrid midnight the sample API already uses the next day", async () => {
    jest.useFakeTimers({ now: new Date("2026-03-29T23:30:00Z") });
    const api = createSampleMunicipalApi();

    await expect(api.present("PRY-EJ-006", "2026-03-29")).rejects.toMatchObject({ status: 422, field: "expected_resumption" });
    const presented = await api.present("PRY-EJ-006", "2026-03-30");
    expect(presented.presented_on).toBe("2026-03-30");
  });
});
