/**
 * RGB-39 contract of `@/lib/risks` (client of `/api/projects/{code}/risks` and `/decisions`, see
 * `backend/app/api/risk_routes.py` and `decision_routes.py`):
 *
 *   Types: RiskKind ("risk" | "issue"), RiskStatus ("proposed" | "open" | "closed" | "dismissed"),
 *   Impact ("low" | "medium" | "high"), RiskAction ("accept" | "dismiss" | "close" | "occur"),
 *   RiskPermissions {can_edit, actions}, Risk {id, kind, status, description, impact, owner_id, response, review_on,
 *   origin_alert, dismissal_reason, from_risk_id, issue_id, version, permissions},
 *   RiskInput {kind, description, impact, owner_id, response: string | null, review_on: string | null},
 *   RiskChanges (Partial of description, impact, owner_id, response, review_on), RiskTransitionInput {action, reason?},
 *   Decision {id, summary, decided_by, decided_on, recorded_by, supersedes, superseded_by, permissions: {can_supersede}},
 *   DecisionInput {summary, decided_by, decided_on, supersedes?}.
 *
 *   HTTP (request defaults to `@/lib/api`'s; code and ids go through encodeURIComponent; ApiError propagates untouched):
 *     fetchRisks(code, request?)                      GET   .../risks
 *     createRisk(code, input, request?)               POST  .../risks                       body = input
 *     proposeRiskFromAlert(code, alertCode, request?) POST  .../risks/from-alert            body = {alert_code}
 *     editRisk(code, id, changes, request?)           PATCH .../risks/{id}                  body = changes
 *     transitionRisk(code, id, transition, request?)  POST  .../risks/{id}/transitions      body = {action[, reason]}
 *     fetchDecisions(code, request?)                  GET   .../decisions
 *     recordDecision(code, input, request?)           POST  .../decisions                   body = input
 *   A body off the contract is ApiError(200, "invalid_risks_response", «La respuesta de los riesgos no es válida.
 *   Inténtalo de nuevo.») or ApiError(200, "invalid_decisions_response", «La respuesta de las decisiones no es válida.
 *   Inténtalo de nuevo.»).
 *
 *   Labels and rules: KIND_LABELS, STATUS_LABELS, IMPACT_LABELS, ACTION_LABELS, validActions(kind, status) (the
 *   server's table, in its order), ACTION_REASONS, EDIT_REASON, OWNER_REQUIRED_TO_ACCEPT, lockReason(status),
 *   supersedeReason(decision), ownerLabel(ownerId, members).
 *
 *   Client validation, mirror of the server (each returns the Spanish message or null):
 *     validateRiskDescription, validateRiskResponse, validateReviewOn, validateOwner, validateDismissalReason,
 *     validateDecisionSummary, validateDecidedBy, validateDecidedOn(draft, today).
 *
 *   Simulated API for the PRY-EJ samples (in memory, never the network):
 *     interface RisksApi { list(code); create(code, input); proposeFromAlert(code, alertCode); edit(code, id, changes);
 *       transition(code, id, transition); listDecisions(code); recordDecision(code, input); members(); alerts(code) }
 *     createRisksApi(request?) -> HTTP (members() is GET /api/members, alerts(code) is GET .../alerts);
 *     createSampleRisksApi({ today? }) -> a fresh in-memory one; risksApiFor(code) -> sample for PRY-EJ-*, HTTP otherwise.
 *     PRY-EJ-001: the editing team, every status, two active alerts (one already proposed) and a decision chain.
 *     PRY-EJ-002: read only (no actions, can_edit false, can_supersede false; writing is 403 forbidden).
 *     Other PRY-EJ samples start empty for an editor; any other code is 404 project_not_found.
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  EDIT_REASON,
  IMPACT_LABELS,
  KIND_LABELS,
  OWNER_REQUIRED_TO_ACCEPT,
  STATUS_LABELS,
  createRisk,
  createRisksApi,
  createSampleRisksApi,
  editRisk,
  fetchDecisions,
  fetchRisks,
  lockReason,
  ownerLabel,
  proposeRiskFromAlert,
  recordDecision,
  risksApiFor,
  supersedeReason,
  transitionRisk,
  validActions,
  validateDecidedBy,
  validateDecidedOn,
  validateDecisionSummary,
  validateDismissalReason,
  validateOwner,
  validateReviewOn,
  validateRiskDescription,
  validateRiskResponse,
} from "@/lib/risks";
import {
  API_DECISION_FIRST,
  API_DECISION_THIRD,
  API_ISSUE_OPEN,
  API_RISK_OPEN,
  API_RISK_PROPOSED,
  MEMBERS,
} from "../helpers/risk-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const failure = (status: number, code: string, message: string, extra: Record<string, unknown> = {}) =>
  json(status, { detail: { code, message, ...extra } });
const INVALID_RISKS = "La respuesta de los riesgos no es válida. Inténtalo de nuevo.";
const INVALID_DECISIONS = "La respuesta de las decisiones no es válida. Inténtalo de nuevo.";
const RISKS = "/api/projects/PRY-2026-001/risks";
const DECISIONS = "/api/projects/PRY-2026-001/decisions";
const TODAY = "2026-12-16";

describe("Spanish labels, actions and reasons", () => {
  it("names kinds, statuses, impacts and actions", () => {
    expect(KIND_LABELS).toEqual({ risk: "Riesgo", issue: "Incidencia" });
    expect(STATUS_LABELS).toEqual({ proposed: "Propuesto", open: "Abierto", closed: "Cerrado", dismissed: "Descartado" });
    expect(IMPACT_LABELS).toEqual({ low: "Bajo", medium: "Medio", high: "Alto" });
    expect(ACTION_LABELS).toEqual({ accept: "Aceptar", dismiss: "Descartar", close: "Cerrar", occur: "Ha ocurrido" });
  });

  it.each([
    ["risk", "proposed", ["accept", "dismiss"]],
    ["risk", "open", ["close", "occur"]],
    ["issue", "open", ["close"]],
    ["risk", "closed", []],
    ["risk", "dismissed", []],
    ["issue", "closed", []],
  ] as const)("a %s %s has the server's valid actions %j", (kind, status, actions) => {
    expect(validActions(kind, status)).toEqual(actions);
  });

  it("says who can act and why a closed or dismissed item cannot be edited", () => {
    expect(EDIT_REASON).toBe("Solo el equipo que edita el proyecto puede modificar los riesgos y las incidencias.");
    expect(ACTION_REASONS).toEqual({
      accept: "Solo el equipo que edita el proyecto puede aceptar un riesgo propuesto.",
      dismiss: "Solo el equipo que edita el proyecto puede descartar un riesgo propuesto.",
      close: "Solo el equipo que edita el proyecto puede cerrar riesgos e incidencias.",
      occur: "Solo el equipo que edita el proyecto puede marcar un riesgo como ocurrido.",
    });
    expect(OWNER_REQUIRED_TO_ACCEPT).toBe("Asigna un propietario antes de aceptarlo.");
    expect(lockReason("closed")).toMatch(/no se puede modificar/);
    expect(lockReason("dismissed")).toMatch(/no se puede modificar/);
    expect(lockReason("open")).toBeNull();
    expect(lockReason("proposed")).toBeNull();
  });

  it("explains why a decision cannot be superseded", () => {
    expect(supersedeReason(API_DECISION_THIRD)).toBeNull();
    expect(supersedeReason(API_DECISION_FIRST)).toBe("Ya fue sustituida: sustituye la más reciente de la cadena.");
    expect(supersedeReason({ ...API_DECISION_THIRD, permissions: { can_supersede: false } })).toBe(
      "Solo el equipo que edita el proyecto puede sustituir decisiones.",
    );
  });

  it("shows the owner by the member's email", () => {
    expect(ownerLabel("MEM-EJ-002", MEMBERS)).toBe("tecnico@ejemplo.example");
    expect(ownerLabel(null, MEMBERS)).toBe("Sin propietario");
    expect(ownerLabel("MEM-UNKNOWN", MEMBERS)).toBe("Persona desconocida");
  });
});

describe("risks over HTTP", () => {
  it("fetchRisks GETs the register and returns it as the API sent it", async () => {
    const { request, fetch } = clientWith(json(200, [API_RISK_OPEN, API_RISK_PROPOSED]));
    const result = await fetchRisks("PRY-2026-001", request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(RISKS);
    expect(init.method).toBe("GET");
    expect(result).toEqual([API_RISK_OPEN, API_RISK_PROPOSED]);
  });

  it("encodes the code and the risk id", async () => {
    const { request, fetch } = clientWith(json(200, API_RISK_OPEN));
    await editRisk("A/B C", "X/Y", { impact: "low" }, request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/A%2FB%20C/risks/X%2FY");
  });

  it("createRisk POSTs the input as it is", async () => {
    const { request, fetch } = clientWith(json(201, API_RISK_OPEN));
    const input = {
      kind: "risk" as const,
      description: "Retraso en la licencia de obra (ejemplo)",
      impact: "high" as const,
      owner_id: "MEM-EJ-001",
      response: null,
      review_on: "2027-01-15",
    };
    expect(await createRisk("PRY-2026-001", input, request)).toEqual(API_RISK_OPEN);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(RISKS);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual(input);
  });

  it("proposeRiskFromAlert POSTs the alert code to /from-alert", async () => {
    const { request, fetch } = clientWith(json(201, API_RISK_PROPOSED));
    expect(await proposeRiskFromAlert("PRY-2026-001", "slope_vs_type", request)).toEqual(API_RISK_PROPOSED);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${RISKS}/from-alert`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ alert_code: "slope_vs_type" });
  });

  it("editRisk PATCHes only the given changes (null clears)", async () => {
    const { request, fetch } = clientWith(json(200, API_RISK_OPEN));
    await editRisk("PRY-2026-001", "RSK-EJ-001", { response: null, owner_id: "MEM-EJ-002" }, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${RISKS}/RSK-EJ-001`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ response: null, owner_id: "MEM-EJ-002" });
  });

  it("transitionRisk POSTs the action, and the reason only when given", async () => {
    const { request, fetch } = clientWith(json(200, API_RISK_OPEN));
    await transitionRisk("PRY-2026-001", "RSK-EJ-002", { action: "dismiss", reason: "No aplica (ejemplo)." }, request);
    await transitionRisk("PRY-2026-001", "RSK-EJ-001", { action: "close" }, request);
    const [[url, first], [, second]] = fetch.mock.calls;
    expect(new URL(url).pathname).toBe(`${RISKS}/RSK-EJ-002/transitions`);
    expect(first.method).toBe("POST");
    expect(JSON.parse(first.body)).toEqual({ action: "dismiss", reason: "No aplica (ejemplo)." });
    expect(JSON.parse(second.body)).toEqual({ action: "close" });
  });

  it.each([
    [404, "project_not_found", "No existe el proyecto PRY-2026-999.", {}],
    [403, "forbidden", "No tienes permiso para modificar los riesgos ni las decisiones de este proyecto.", { allowed: ["Gerencia"] }],
    [409, "risk_locked", "El riesgo o la incidencia está cerrado o descartado: no se puede modificar.", { status: "closed" }],
    [422, "invalid_field", "El campo «Propietario» no es válido: es obligatorio.", { field: "owner_id" }],
  ])("%s %s is an ApiError with the server's message (and field)", async (status, code, message, extra) => {
    const { request } = clientWith(failure(status, code, message, extra));
    const error = await editRisk("PRY-2026-001", "RSK-EJ-001", { owner_id: "" }, request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
    if ("field" in extra) expect(error.field).toBe(extra.field);
  });

  it.each([
    ["not an array", "texto"],
    ["an object", { risks: [] }],
    ["a risk without id", [{ ...API_RISK_OPEN, id: undefined }]],
    ["an unknown kind", [{ ...API_RISK_OPEN, kind: "threat" }]],
    ["an unknown status", [{ ...API_RISK_OPEN, status: "pending" }]],
    ["an unknown impact", [{ ...API_RISK_OPEN, impact: "huge" }]],
    ["a version that is not a number", [{ ...API_RISK_OPEN, version: "1" }]],
    ["no permissions", [{ ...API_RISK_OPEN, permissions: undefined }]],
    ["permissions without actions", [{ ...API_RISK_OPEN, permissions: { can_edit: true } }]],
  ])("a list with %s is invalid_risks_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await fetchRisks("PRY-2026-001", request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_risks_response", message: INVALID_RISKS });
  });

  it("a write answered with something that is not a risk is invalid_risks_response", async () => {
    const { request } = clientWith(json(200, { ok: true }));
    const error = await transitionRisk("PRY-2026-001", "RSK-EJ-001", { action: "close" }, request).catch((e) => e);
    expect(error).toMatchObject({ code: "invalid_risks_response", message: INVALID_RISKS });
  });
});

describe("decisions over HTTP", () => {
  it("fetchDecisions GETs the register", async () => {
    const { request, fetch } = clientWith(json(200, [API_DECISION_FIRST, API_DECISION_THIRD]));
    expect(await fetchDecisions("PRY-2026-001", request)).toEqual([API_DECISION_FIRST, API_DECISION_THIRD]);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(DECISIONS);
    expect(init.method).toBe("GET");
  });

  it("recordDecision POSTs what, who, when and the superseded decision", async () => {
    const { request, fetch } = clientWith(json(201, API_DECISION_THIRD));
    const input = {
      summary: "Fachada de piedra con zócalo de hormigón (ejemplo)",
      decided_by: "Dirección del estudio (ejemplo)",
      decided_on: "2026-12-01",
      supersedes: "DEC-EJ-002",
    };
    expect(await recordDecision("PRY-2026-001", input, request)).toEqual(API_DECISION_THIRD);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(DECISIONS);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual(input);
  });

  it("409 decision_already_superseded is an ApiError with the server's message", async () => {
    const message = "Esa decisión ya fue sustituida por otra: sustituye la más reciente en su lugar.";
    const { request } = clientWith(failure(409, "decision_already_superseded", message, { decision_id: "DEC-EJ-001" }));
    const error = await recordDecision(
      "PRY-2026-001",
      { summary: "X", decided_by: "Y", decided_on: TODAY, supersedes: "DEC-EJ-001" },
      request,
    ).catch((e) => e);
    expect(error).toMatchObject({ status: 409, code: "decision_already_superseded", message });
  });

  it.each([
    ["not an array", { decisions: [] }],
    ["a decision without summary", [{ ...API_DECISION_FIRST, summary: undefined }]],
    ["a decision without date", [{ ...API_DECISION_FIRST, decided_on: 20261102 }]],
    ["a decision without permissions", [{ ...API_DECISION_FIRST, permissions: undefined }]],
    ["permissions without can_supersede", [{ ...API_DECISION_FIRST, permissions: {} }]],
  ])("a list with %s is invalid_decisions_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await fetchDecisions("PRY-2026-001", request).catch((e) => e);
    expect(error).toMatchObject({ status: 200, code: "invalid_decisions_response", message: INVALID_DECISIONS });
  });
});

describe("client validation (mirror of the server)", () => {
  it("the description is required, storable and at most 2000 characters", () => {
    expect(validateRiskDescription("Retraso (ejemplo)")).toBeNull();
    expect(validateRiskDescription("x".repeat(2000))).toBeNull();
    expect(validateRiskDescription("   ")).toBe("La descripción es obligatoria.");
    expect(validateRiskDescription("x".repeat(2001))).toMatch(/2000/);
    expect(validateRiskDescription("a\u0000b")).toMatch(/caracteres no válidos/);
  });

  it("the response is optional and at most 2000 characters", () => {
    expect(validateRiskResponse("")).toBeNull();
    expect(validateRiskResponse("Plan (ejemplo)")).toBeNull();
    expect(validateRiskResponse("x".repeat(2001))).toMatch(/2000/);
  });

  it("the review date is optional, ISO and must exist", () => {
    expect(validateReviewOn("")).toBeNull();
    expect(validateReviewOn("2027-01-15")).toBeNull();
    expect(validateReviewOn("15/01/2027")).toBe("La fecha debe tener el formato AAAA-MM-DD.");
    expect(validateReviewOn("2027-02-30")).toBe("La fecha no existe.");
  });

  it("the owner is required", () => {
    expect(validateOwner("MEM-EJ-001")).toBeNull();
    expect(validateOwner("")).toBe("El propietario es obligatorio.");
  });

  it("the dismissal reason is required and at most 1000 characters", () => {
    expect(validateDismissalReason("No aplica (ejemplo).")).toBeNull();
    expect(validateDismissalReason("  ")).toBe("El motivo es obligatorio.");
    expect(validateDismissalReason("x".repeat(1001))).toMatch(/1000/);
  });

  it("a decision needs what (<= 2000), who (<= 200) and a date that is not in the future", () => {
    expect(validateDecisionSummary("Fachada (ejemplo)")).toBeNull();
    expect(validateDecisionSummary("")).toBe("Indica qué se decidió.");
    expect(validateDecisionSummary("x".repeat(2001))).toMatch(/2000/);
    expect(validateDecidedBy("Cliente (ejemplo)")).toBeNull();
    expect(validateDecidedBy(" ")).toBe("Indica quién tomó la decisión.");
    expect(validateDecidedBy("x".repeat(201))).toMatch(/200/);
    expect(validateDecidedOn(TODAY, TODAY)).toBeNull();
    expect(validateDecidedOn("2026-01-01", TODAY)).toBeNull();
    expect(validateDecidedOn("", TODAY)).toBe("Indica la fecha de la decisión.");
    expect(validateDecidedOn("2026-12-17", TODAY)).toBe("La fecha de la decisión no puede ser futura.");
    expect(validateDecidedOn("2026-13-01", TODAY)).toMatch(/no existe|AAAA-MM-DD/);
  });
});

describe("simulated API for the PRY-EJ samples", () => {
  const original = globalThis.fetch;
  let calls: string[] = [];
  beforeEach(() => {
    calls = [];
    globalThis.fetch = (async (url: string) => {
      calls.push(String(url));
      return { ok: true, status: 200, text: async () => JSON.stringify([]) };
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = original;
  });

  const sample = () => createSampleRisksApi({ today: TODAY });

  it("an unknown code is 404 project_not_found", async () => {
    await expect(sample().list("PRY-NOPE")).rejects.toMatchObject({ status: 404, code: "project_not_found" });
    await expect(sample().listDecisions("PRY-NOPE")).rejects.toMatchObject({ status: 404, code: "project_not_found" });
  });

  it("PRY-EJ-001 shows every status of risks and issues, with the editor's permissions", async () => {
    const list = await sample().list("PRY-EJ-001");
    const pairs = new Set(list.map((r) => `${r.kind}:${r.status}`));
    for (const pair of ["risk:proposed", "risk:open", "risk:closed", "risk:dismissed", "issue:open"]) expect(pairs).toContain(pair);
    for (const r of list) expect(r.permissions.actions).toEqual(validActions(r.kind, r.status));
    const occurred = list.find((r) => r.kind === "risk" && r.issue_id !== null)!;
    expect(list.find((r) => r.id === occurred.issue_id)).toMatchObject({ kind: "issue", from_risk_id: occurred.id });
  });

  it("PRY-EJ-001 has fictitious members and two active alerts, one of them already proposed", async () => {
    const api = sample();
    const members = await api.members();
    expect(members.length).toBeGreaterThan(0);
    for (const m of members) expect(m.email).toMatch(/@ejemplo\.example$/);
    const alerts = await api.alerts("PRY-EJ-001");
    expect(alerts).toHaveLength(2);
    const list = await api.list("PRY-EJ-001");
    const pending = alerts.filter((a) => list.some((r) => r.origin_alert === a.code && (r.status === "proposed" || r.status === "open")));
    expect(pending).toHaveLength(1);
  });

  it("PRY-EJ-001 has a chain of decisions", async () => {
    const decisions = await sample().listDecisions("PRY-EJ-001");
    const superseded = decisions.filter((d) => d.superseded_by !== null);
    expect(superseded.length).toBeGreaterThanOrEqual(2);
    for (const d of superseded) {
      expect(d.permissions.can_supersede).toBe(false);
      expect(decisions.find((n) => n.id === d.superseded_by)?.supersedes).toBe(d.id);
    }
  });

  it("PRY-EJ-002 is read only: no actions and every write is 403 forbidden", async () => {
    const api = sample();
    const list = await api.list("PRY-EJ-002");
    expect(list.length).toBeGreaterThan(0);
    for (const r of list) expect(r.permissions).toEqual({ can_edit: false, actions: [] });
    for (const d of await api.listDecisions("PRY-EJ-002")) expect(d.permissions.can_supersede).toBe(false);
    const open = list.find((r) => r.status === "open")!;
    await expect(api.transition("PRY-EJ-002", open.id, { action: "close" })).rejects.toMatchObject({ status: 403, code: "forbidden" });
    await expect(
      api.recordDecision("PRY-EJ-002", { summary: "X (ejemplo)", decided_by: "Y (ejemplo)", decided_on: TODAY }),
    ).rejects.toMatchObject({ status: 403, code: "forbidden" });
  });

  it("other samples start empty", async () => {
    expect(await sample().list("PRY-EJ-003")).toEqual([]);
    expect(await sample().listDecisions("PRY-EJ-003")).toEqual([]);
  });

  it("creating validates like the server and adds an open item, version 1", async () => {
    const api = sample();
    const base = { kind: "risk" as const, description: "Nuevo riesgo (ejemplo)", impact: "low" as const, owner_id: "", response: null, review_on: null };
    await expect(api.create("PRY-EJ-003", base)).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "owner_id" });
    const [member] = await api.members();
    await expect(api.create("PRY-EJ-003", { ...base, owner_id: member.id, description: " " })).rejects.toMatchObject({
      status: 422,
      field: "description",
    });
    await expect(api.create("PRY-EJ-003", { ...base, owner_id: member.id, review_on: "2027-02-30" })).rejects.toMatchObject({
      status: 422,
      field: "review_on",
    });
    const created = await api.create("PRY-EJ-003", { ...base, owner_id: member.id });
    expect(created).toMatchObject({ kind: "risk", status: "open", version: 1, owner_id: member.id });
    expect(created.permissions).toEqual({ can_edit: true, actions: ["close", "occur"] });
    expect((await api.list("PRY-EJ-003")).map((r) => r.id)).toContain(created.id);
  });

  it("proposing from an alert creates a proposed risk without owner; twice is 409, unknown is 422", async () => {
    const api = sample();
    const alerts = await api.alerts("PRY-EJ-001");
    const list = await api.list("PRY-EJ-001");
    const free = alerts.find((a) => !list.some((r) => r.origin_alert === a.code))!;
    const proposed = await api.proposeFromAlert("PRY-EJ-001", free.code);
    expect(proposed).toMatchObject({
      kind: "risk",
      status: "proposed",
      owner_id: null,
      origin_alert: free.code,
      description: free.message,
      response: free.suggestion,
      impact: free.severity === "warning" ? "medium" : "low",
    });
    expect(proposed.permissions.actions).toEqual(["accept", "dismiss"]);
    await expect(api.proposeFromAlert("PRY-EJ-001", free.code)).rejects.toMatchObject({ status: 409, code: "alert_already_proposed" });
    await expect(api.proposeFromAlert("PRY-EJ-001", "nope")).rejects.toMatchObject({ status: 422, code: "unknown_alert" });
  });

  it("accepting needs an owner; dismissing needs a reason", async () => {
    const api = sample();
    const proposed = (await api.list("PRY-EJ-001")).find((r) => r.status === "proposed")!;
    expect(proposed.owner_id).toBeNull();
    await expect(api.transition("PRY-EJ-001", proposed.id, { action: "accept" })).rejects.toMatchObject({
      status: 422,
      field: "owner_id",
    });
    await expect(api.transition("PRY-EJ-001", proposed.id, { action: "dismiss", reason: " " })).rejects.toMatchObject({
      status: 422,
      field: "reason",
    });
    const [member] = await api.members();
    const owned = await api.edit("PRY-EJ-001", proposed.id, { owner_id: member.id });
    expect(owned.version).toBe(proposed.version + 1);
    const accepted = await api.transition("PRY-EJ-001", proposed.id, { action: "accept" });
    expect(accepted).toMatchObject({ status: "open", permissions: { can_edit: true, actions: ["close", "occur"] } });
  });

  it("dismissing keeps the reason and locks the risk", async () => {
    const api = sample();
    const proposed = (await api.list("PRY-EJ-001")).find((r) => r.status === "proposed")!;
    const dismissed = await api.transition("PRY-EJ-001", proposed.id, { action: "dismiss", reason: "  No aplica (ejemplo).  " });
    expect(dismissed).toMatchObject({ status: "dismissed", dismissal_reason: "No aplica (ejemplo).", permissions: { can_edit: false, actions: [] } });
    await expect(api.edit("PRY-EJ-001", proposed.id, { impact: "low" })).rejects.toMatchObject({ status: 409, code: "risk_locked" });
  });

  it("«occur» closes the risk and creates an open issue linked both ways", async () => {
    const api = sample();
    const open = (await api.list("PRY-EJ-001")).find((r) => r.kind === "risk" && r.status === "open")!;
    const closed = await api.transition("PRY-EJ-001", open.id, { action: "occur" });
    expect(closed).toMatchObject({ status: "closed", issue_id: expect.any(String) });
    const issue = (await api.list("PRY-EJ-001")).find((r) => r.id === closed.issue_id)!;
    expect(issue).toMatchObject({ kind: "issue", status: "open", from_risk_id: open.id, description: open.description, version: 1 });
    await expect(api.transition("PRY-EJ-001", open.id, { action: "occur" })).rejects.toMatchObject({ status: 409, code: "invalid_transition" });
  });

  it("an issue cannot «occur»", async () => {
    const api = sample();
    const issue = (await api.list("PRY-EJ-001")).find((r) => r.kind === "issue" && r.status === "open")!;
    await expect(api.transition("PRY-EJ-001", issue.id, { action: "occur" })).rejects.toMatchObject({ status: 409, code: "invalid_transition" });
  });

  it("recording a decision validates; superseding marks the old one; twice is 409", async () => {
    const api = sample();
    await expect(
      api.recordDecision("PRY-EJ-003", { summary: "X (ejemplo)", decided_by: "Y (ejemplo)", decided_on: "2026-12-17" }),
    ).rejects.toMatchObject({ status: 422, code: "invalid_field", field: "decided_on" });
    const first = await api.recordDecision("PRY-EJ-003", { summary: "Primera (ejemplo)", decided_by: "Cliente (ejemplo)", decided_on: TODAY });
    expect(first).toMatchObject({ supersedes: null, superseded_by: null, permissions: { can_supersede: true } });
    const second = await api.recordDecision("PRY-EJ-003", {
      summary: "Segunda (ejemplo)",
      decided_by: "Cliente (ejemplo)",
      decided_on: TODAY,
      supersedes: first.id,
    });
    expect(second.supersedes).toBe(first.id);
    const old = (await api.listDecisions("PRY-EJ-003")).find((d) => d.id === first.id)!;
    expect(old).toMatchObject({ superseded_by: second.id, permissions: { can_supersede: false } });
    await expect(
      api.recordDecision("PRY-EJ-003", { summary: "Otra (ejemplo)", decided_by: "Cliente (ejemplo)", decided_on: TODAY, supersedes: first.id }),
    ).rejects.toMatchObject({ status: 409, code: "decision_already_superseded" });
  });

  it("each simulated API keeps its own state and never touches the network", async () => {
    const first = sample();
    const open = (await first.list("PRY-EJ-001")).find((r) => r.status === "open" && r.kind === "risk")!;
    await first.transition("PRY-EJ-001", open.id, { action: "close" });
    expect((await sample().list("PRY-EJ-001")).find((r) => r.id === open.id)?.status).toBe("open");
    await first.alerts("PRY-EJ-001");
    await first.members();
    await first.listDecisions("PRY-EJ-001");
    expect(calls).toEqual([]);
  });

  it("risksApiFor: a PRY-EJ sample never touches the network; a real project goes through the API", async () => {
    await risksApiFor("PRY-EJ-001").list("PRY-EJ-001");
    expect(calls).toEqual([]);
    await risksApiFor("PRY-2026-001").list("PRY-2026-001");
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/api\/projects\/PRY-2026-001\/risks$/);
  });

  it("createRisksApi uses the given request for every call", async () => {
    const fetch = jest.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url).pathname;
      if (path === "/api/members") return json(200, { members: MEMBERS });
      if (path.endsWith("/alerts")) return json(200, { alerts: [] });
      if (path.endsWith("/decisions")) return json(init?.method === "GET" ? 200 : 201, init?.method === "GET" ? [] : API_DECISION_THIRD);
      return json(200, init?.method === "GET" ? [API_ISSUE_OPEN] : API_ISSUE_OPEN);
    });
    const api = createRisksApi(createApiClient({ baseUrl: "http://api", fetch }).request);
    await api.list("PRY-2026-001");
    await api.create("PRY-2026-001", { kind: "issue", description: "X", impact: "low", owner_id: "MEM-EJ-001", response: null, review_on: null });
    await api.proposeFromAlert("PRY-2026-001", "slope_vs_type");
    await api.edit("PRY-2026-001", "RSK-EJ-003", { impact: "high" });
    await api.transition("PRY-2026-001", "RSK-EJ-003", { action: "close" });
    await api.listDecisions("PRY-2026-001");
    await api.recordDecision("PRY-2026-001", { summary: "X", decided_by: "Y", decided_on: TODAY });
    expect(await api.members()).toEqual(MEMBERS);
    expect(await api.alerts("PRY-2026-001")).toEqual([]);
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init?.method])).toEqual([
      [RISKS, "GET"],
      [RISKS, "POST"],
      [`${RISKS}/from-alert`, "POST"],
      [`${RISKS}/RSK-EJ-003`, "PATCH"],
      [`${RISKS}/RSK-EJ-003/transitions`, "POST"],
      [DECISIONS, "GET"],
      [DECISIONS, "POST"],
      ["/api/members", "GET"],
      ["/api/projects/PRY-2026-001/alerts", "GET"],
    ]);
  });
});
