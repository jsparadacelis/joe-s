/**
 * RGB-40 contract of `@/lib/tasks` (client of `/api/projects/{code}/tasks` and `/wip-limit`, see
 * `backend/app/api/task_routes.py`):
 *
 *   Types: TaskStatus ("todo" | "in_progress" | "done" | "discarded"), TaskAction ("start" | "finish" | "return" |
 *   "reopen" | "discard"), TaskPermissions {can_edit, actions, can_commit_weeks}, TaskCommitment {week_start,
 *   fulfilled, miss_cause, permissions: {can_withdraw, can_record_cause}}, Task {id, project_id, phase, title,
 *   assignee_id, status, discard_reason, completed_on, created_by, version, permissions, commitments},
 *   PendingCause/CommitmentView {…commitment JSON…, task_title, task_phase, task_status, can_record_cause},
 *   TaskBoard {phase, current_phase, week_start, wip_limit, over_limit, columns: {todo, in_progress,
 *   done_this_week}, commitment: {total, fulfilled}, pending_causes, permissions: {can_edit, can_edit_wip_limit}},
 *   TaskInput {title, assignee_id?}, TaskChanges (Partial of title, assignee_id), TaskTransitionInput {action,
 *   reason?}.
 *
 *   HTTP (request defaults to `@/lib/api`'s; code, ids and week_start go through encodeURIComponent; ApiError
 *   propagates untouched):
 *     fetchBoard(code, phase?, request?)              GET    .../tasks[?phase=N]
 *     createTask(code, input, request?)               POST   .../tasks
 *     editTask(code, id, changes, request?)           PATCH  .../tasks/{id}
 *     transitionTask(code, id, transition, request?)  POST   .../tasks/{id}/transitions
 *     commitTask(code, id, weekStart, request?)       PUT    .../tasks/{id}/commitments/{week_start}
 *     withdrawCommitment(code, id, weekStart, request?) DELETE .../tasks/{id}/commitments/{week_start}
 *     recordMissCause(code, id, weekStart, cause, request?) PUT .../commitments/{week_start}/miss-cause {cause}
 *     editWipLimit(code, limit, request?)             PUT    /api/projects/{code}/wip-limit {limit}
 *   A body off the contract is ApiError(200, "invalid_tasks_response", «La respuesta de las tareas no es válida.
 *   Inténtalo de nuevo.»).
 *
 *   Labels and formatting: STATUS_LABELS, ACTION_LABELS, phaseLabel, actionAriaLabel, weekRangeLabel (UTC, never
 *   the browser's zone), addDaysIso, commitmentLabel, commitmentSummary, assigneeLabel.
 *
 *   Client validation, mirror of the server (each returns the Spanish message or null):
 *     validateTaskTitle, validateDiscardReason, validateMissCause, validateWipLimit.
 *
 *   Simulated API for the PRY-EJ samples (in memory, never the network):
 *     interface TasksApi { board, create, edit, transition, commit, withdraw, recordCause, setWipLimit, members }
 *     createTasksApi(request?) -> HTTP (members() is GET /api/members);
 *     createSampleTasksApi({ today? }) -> fresh in-memory one; tasksApiFor(code) -> sample for PRY-EJ-*, HTTP
 *     otherwise. PRY-EJ-001: editor, tasks in the three columns, commitments this and next week, one pending miss
 *     cause, previous-phase tasks read only. PRY-EJ-002: read only (no actions, 403 on every write).
 *     PRY-EJ-003: over the WIP limit. Other samples start empty for an editor; unknown code is 404.
 */
import { ApiError, createApiClient, type ResponseLike } from "@/lib/api";
import {
  ACTION_LABELS,
  STATUS_LABELS,
  actionAriaLabel,
  addDaysIso,
  assigneeLabel,
  commitmentLabel,
  commitmentSummary,
  commitTask,
  createSampleTasksApi,
  createTask,
  createTasksApi,
  editTask,
  editWipLimit,
  fetchBoard,
  phaseLabel,
  recordMissCause,
  tasksApiFor,
  transitionTask,
  validateDiscardReason,
  validateMissCause,
  validateTaskTitle,
  validateWipLimit,
  weekRangeLabel,
  withdrawCommitment,
} from "@/lib/tasks";
import { TASK_MEMBERS, board, task } from "../helpers/task-fixtures";

function json(status: number, body?: unknown): ResponseLike {
  return { ok: status >= 200 && status < 300, status, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
}
function clientWith(response: ResponseLike) {
  const fetch = jest.fn().mockResolvedValue(response);
  return { request: createApiClient({ baseUrl: "http://api", fetch }).request, fetch };
}
const failure = (status: number, code: string, message: string, extra: Record<string, unknown> = {}) =>
  json(status, { detail: { code, message, ...extra } });

const INVALID = "La respuesta de las tareas no es válida. Inténtalo de nuevo.";
const CODE = "PRY-2026-001";
const TASKS = `/api/projects/${CODE}/tasks`;
const WIP = `/api/projects/${CODE}/wip-limit`;
const TODAY = "2026-12-24";
const WEEK = "2026-12-21";
const NEXT_WEEK = "2026-12-28";

describe("Spanish labels, dates and texts", () => {
  it("names statuses and actions", () => {
    expect(STATUS_LABELS).toEqual({
      todo: "Por hacer",
      in_progress: "En curso",
      done: "Hecha",
      discarded: "Descartada",
    });
    expect(ACTION_LABELS).toEqual({
      start: "Empezar",
      finish: "Hecho",
      return: "Volver a por hacer",
      reopen: "Reabrir",
      discard: "Descartar",
    });
  });

  it("names a phase with its number and name", () => {
    expect(phaseLabel(0)).toBe("0 · Oportunidad");
    expect(phaseLabel(3)).toBe("3 · Anteproyecto");
    expect(phaseLabel(7)).toBe("7 · Cierre");
  });

  it("gives every action an accessible name with the task title", () => {
    expect(actionAriaLabel("start", "Revisar la memoria")).toBe("Empezar la tarea «Revisar la memoria»");
    expect(actionAriaLabel("finish", "Revisar la memoria")).toBe("Marcar como hecha la tarea «Revisar la memoria»");
    expect(actionAriaLabel("return", "Revisar la memoria")).toBe("Volver a por hacer la tarea «Revisar la memoria»");
    expect(actionAriaLabel("reopen", "Revisar la memoria")).toBe("Reabrir la tarea «Revisar la memoria»");
    expect(actionAriaLabel("discard", "Revisar la memoria")).toBe("Descartar la tarea «Revisar la memoria»");
  });

  it("formats the week range from week_start without the browser's timezone", () => {
    expect(weekRangeLabel("2026-12-21")).toBe("Semana del 21 al 27 de diciembre");
    expect(weekRangeLabel("2026-11-30")).toBe("Semana del 30 de noviembre al 6 de diciembre");
    expect(weekRangeLabel("2026-12-28")).toBe("Semana del 28 de diciembre de 2026 al 3 de enero de 2027");
    expect(addDaysIso("2026-12-28", 7)).toBe("2027-01-04");
  });

  it("summarizes the weekly commitment", () => {
    expect(commitmentSummary({ total: 2, fulfilled: 1 })).toBe(
      "Compromiso: 2 tareas · cumplidas 1 · lo no cumplido se registra con su causa desde el viernes",
    );
  });

  it("names commitments of the current and the next week", () => {
    expect(commitmentLabel(WEEK, WEEK)).toBe("comprometida");
    expect(commitmentLabel(NEXT_WEEK, WEEK)).toBe("comprometida la próxima semana");
  });

  it("shows the assignee's email or «Sin responsable»", () => {
    expect(assigneeLabel("MEM-EJ-002", TASK_MEMBERS)).toBe("tecnico@ejemplo.example");
    expect(assigneeLabel(null, TASK_MEMBERS)).toBe("Sin responsable");
    expect(assigneeLabel("MEM-UNKNOWN", TASK_MEMBERS)).toBe("Persona desconocida");
  });
});

describe("tasks over HTTP", () => {
  it("fetchBoard GETs the board of the current phase by default", async () => {
    const expected = board();
    const { request, fetch } = clientWith(json(200, expected));
    expect(await fetchBoard(CODE, undefined, request)).toEqual(expected);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(TASKS);
    expect(new URL(url).search).toBe("");
    expect(init.method).toBe("GET");
  });

  it("fetchBoard asks for the requested phase and encodes the code", async () => {
    const { request, fetch } = clientWith(json(200, board({ phase: 2 })));
    await fetchBoard("A/B C", 2, request);
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe("/api/projects/A%2FB%20C/tasks");
    expect(new URL(fetch.mock.calls[0][0]).searchParams.get("phase")).toBe("2");
  });

  it("createTask POSTs title and optional assignee", async () => {
    const { request, fetch } = clientWith(json(201, task()));
    expect(await createTask(CODE, { title: "Revisar la memoria (ejemplo)", assignee_id: "MEM-EJ-001" }, request)).toEqual(
      task(),
    );
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(TASKS);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ title: "Revisar la memoria (ejemplo)", assignee_id: "MEM-EJ-001" });
  });

  it("createTask omits assignee_id when there is no assignee", async () => {
    const { request, fetch } = clientWith(json(201, task({ assignee_id: null })));
    await createTask(CODE, { title: "Revisar la memoria (ejemplo)" }, request);
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ title: "Revisar la memoria (ejemplo)" });
  });

  it("editTask PATCHes title and assignee (null clears the assignee)", async () => {
    const { request, fetch } = clientWith(json(200, task({ assignee_id: null, version: 2 })));
    await editTask(CODE, "TSK/EJ 1", { title: "Otro título (ejemplo)", assignee_id: null }, request);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(`${TASKS}/TSK%2FEJ%201`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({ title: "Otro título (ejemplo)", assignee_id: null });
  });

  it("transitionTask POSTs the action, and the reason only when given", async () => {
    const { request, fetch } = clientWith(json(200, task({ status: "discarded" })));
    await transitionTask(CODE, "TSK-EJ-001", { action: "discard", reason: "Ya no hace falta (ejemplo)." }, request);
    await transitionTask(CODE, "TSK-EJ-001", { action: "start" }, request);
    const [[url, first], [, second]] = fetch.mock.calls;
    expect(new URL(url).pathname).toBe(`${TASKS}/TSK-EJ-001/transitions`);
    expect(first.method).toBe("POST");
    expect(JSON.parse(first.body)).toEqual({ action: "discard", reason: "Ya no hace falta (ejemplo)." });
    expect(JSON.parse(second.body)).toEqual({ action: "start" });
  });

  it("commitTask PUTs the week, withdraws with DELETE and records the cause with PUT", async () => {
    const commitment = {
      id: "CMT-EJ-001",
      project_id: "PRJ-EJ-001",
      task_id: "TSK-EJ-001",
      week_start: WEEK,
      committed_by: "usuario-ejemplo",
      committed_at: "2026-12-21T09:00:00+00:00",
      withdrawn_at: null,
      miss_cause: null,
      cause_recorded_by: null,
      cause_recorded_at: null,
      version: 1,
      active: true,
      fulfilled: false,
      task_title: "Revisar la memoria del proyecto (ejemplo)",
      task_phase: 3,
      task_status: "todo",
      can_record_cause: false,
    };
    const { request, fetch } = clientWith(json(200, commitment));
    expect(await commitTask(CODE, "TSK-EJ-001", WEEK, request)).toEqual(commitment);
    await withdrawCommitment(CODE, "TSK-EJ-001", WEEK, request);
    await recordMissCause(CODE, "TSK-EJ-001", WEEK, "El cliente no envió la documentación (ejemplo).", request);
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init.method, init.body && JSON.parse(init.body)])).toEqual([
      [`${TASKS}/TSK-EJ-001/commitments/${WEEK}`, "PUT", undefined],
      [`${TASKS}/TSK-EJ-001/commitments/${WEEK}`, "DELETE", undefined],
      [
        `${TASKS}/TSK-EJ-001/commitments/${WEEK}/miss-cause`,
        "PUT",
        { cause: "El cliente no envió la documentación (ejemplo)." },
      ],
    ]);
  });

  it("editWipLimit PUTs the limit and returns it", async () => {
    const { request, fetch } = clientWith(json(200, { wip_limit: 6 }));
    expect(await editWipLimit(CODE, 6, request)).toBe(6);
    const [url, init] = fetch.mock.calls[0];
    expect(new URL(url).pathname).toBe(WIP);
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ limit: 6 });
  });

  it.each([
    [404, "project_not_found", "No existe el proyecto PRY-2026-001.", {}],
    [
      403,
      "forbidden",
      "No tienes permiso para modificar las tareas ni los compromisos de este proyecto. Pueden hacerlo: Gerencia.",
      { allowed: ["Gerencia"] },
    ],
    [409, "withdrawal_closed", "El compromiso ya no se puede retirar: solo hasta el jueves de su semana.", {}],
    [422, "invalid_field", "El campo «Título» no es válido: es obligatorio.", { field: "title" }],
  ])("%s %s is an ApiError with the server's message (and field)", async (status, code, message, extra) => {
    const { request } = clientWith(failure(status, code, message, extra));
    const error = await transitionTask(CODE, "TSK-EJ-001", { action: "start" }, request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status, code, message });
    if ("field" in extra) expect(error.field).toBe(extra.field);
  });

  it.each([
    ["not an object", []],
    ["no columns", { ...board(), columns: undefined }],
    ["missing todo", { ...board(), columns: { in_progress: [], done_this_week: [] } }],
    ["a task without permissions", { ...board(), columns: { todo: [{ ...task(), permissions: undefined }], in_progress: [], done_this_week: [] } }],
    ["a task with an unknown status", { ...board(), columns: { todo: [{ ...task(), status: "blocked" }], in_progress: [], done_this_week: [] } }],
    ["a task with an unknown action", { ...board(), columns: { todo: [{ ...task(), permissions: { can_edit: true, actions: ["fly"], can_commit_weeks: [] } }], in_progress: [], done_this_week: [] } }],
    ["a pending cause without task_title", { ...board(), pending_causes: [{ id: "CMT-EJ-001" }] }],
    ["a board without permissions", { ...board(), permissions: undefined }],
    ["a commitment without can_withdraw", { ...board(), columns: { todo: [{ ...task(), commitments: [{ week_start: WEEK, fulfilled: false, miss_cause: null, permissions: {} }] }], in_progress: [], done_this_week: [] } }],
  ])("a board with %s is invalid_tasks_response", async (_name, body) => {
    const { request } = clientWith(json(200, body));
    const error = await fetchBoard(CODE, undefined, request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_tasks_response", message: INVALID });
  });

  it("a write answered with something that is not a task is invalid_tasks_response", async () => {
    const { request } = clientWith(json(200, { ok: true }));
    const error = await transitionTask(CODE, "TSK-EJ-001", { action: "start" }, request).catch((e) => e);
    expect(error).toMatchObject({ code: "invalid_tasks_response", message: INVALID });
  });

  it("createTasksApi wires every call to the given request", async () => {
    const fetch = jest.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url).pathname;
      if (path === "/api/members") return json(200, { members: TASK_MEMBERS });
      if (path.endsWith("/wip-limit")) return json(200, { wip_limit: 5 });
      if (init?.method === "GET") return json(200, board());
      if (path.includes("/commitments/")) {
        return json(200, {
          id: "CMT-EJ-001",
          project_id: "PRJ-EJ-001",
          task_id: "TSK-EJ-001",
          week_start: WEEK,
          committed_by: "usuario-ejemplo",
          committed_at: "2026-12-21T09:00:00+00:00",
          withdrawn_at: null,
          miss_cause: null,
          cause_recorded_by: null,
          cause_recorded_at: null,
          version: 1,
          active: true,
          fulfilled: false,
          task_title: "Revisar la memoria (ejemplo)",
          task_phase: 3,
          task_status: "todo",
          can_record_cause: false,
        });
      }
      return json(init?.method === "POST" ? 201 : 200, task());
    });
    const api = createTasksApi(createApiClient({ baseUrl: "http://api", fetch }).request);
    await api.board(CODE);
    await api.board(CODE, 2);
    await api.create(CODE, { title: "Revisar la memoria (ejemplo)" });
    await api.edit(CODE, "TSK-EJ-001", { title: "Otro (ejemplo)" });
    await api.transition(CODE, "TSK-EJ-001", { action: "start" });
    await api.commit(CODE, "TSK-EJ-001", WEEK);
    await api.withdraw(CODE, "TSK-EJ-001", WEEK);
    await api.recordCause(CODE, "TSK-EJ-001", WEEK, "Motivo (ejemplo).");
    expect(await api.setWipLimit(CODE, 5)).toBe(5);
    expect(await api.members()).toEqual(TASK_MEMBERS);
    expect(fetch.mock.calls.map(([url, init]) => [new URL(url).pathname, init?.method ?? "GET"])).toEqual([
      [TASKS, "GET"],
      [TASKS, "GET"],
      [TASKS, "POST"],
      [`${TASKS}/TSK-EJ-001`, "PATCH"],
      [`${TASKS}/TSK-EJ-001/transitions`, "POST"],
      [`${TASKS}/TSK-EJ-001/commitments/${WEEK}`, "PUT"],
      [`${TASKS}/TSK-EJ-001/commitments/${WEEK}`, "DELETE"],
      [`${TASKS}/TSK-EJ-001/commitments/${WEEK}/miss-cause`, "PUT"],
      [WIP, "PUT"],
      ["/api/members", "GET"],
    ]);
  });
});

describe("client validation (mirror of the server)", () => {
  it("the title is required, storable and at most 300 characters", () => {
    expect(validateTaskTitle("Revisar la memoria (ejemplo)")).toBeNull();
    expect(validateTaskTitle("x".repeat(300))).toBeNull();
    expect(validateTaskTitle("   ")).toBe("El título es obligatorio.");
    expect(validateTaskTitle("x".repeat(301))).toMatch(/300/);
    expect(validateTaskTitle("a\u0000b")).toMatch(/caracteres no válidos/);
  });

  it("the discard reason is required, storable and at most 1000 characters", () => {
    expect(validateDiscardReason("Ya no hace falta (ejemplo).")).toBeNull();
    expect(validateDiscardReason("x".repeat(1000))).toBeNull();
    expect(validateDiscardReason(" ")).toBe("El motivo es obligatorio.");
    expect(validateDiscardReason("x".repeat(1001))).toMatch(/1000/);
  });

  it("the miss cause is required, storable and at most 1000 characters", () => {
    expect(validateMissCause("El cliente no envió la documentación (ejemplo).")).toBeNull();
    expect(validateMissCause("x".repeat(1000))).toBeNull();
    expect(validateMissCause("")).toBe("El motivo de incumplimiento es obligatorio.");
    expect(validateMissCause("x".repeat(1001))).toMatch(/1000/);
  });

  it("the WIP limit is an integer from 1 to 20", () => {
    expect(validateWipLimit("1")).toBeNull();
    expect(validateWipLimit("4")).toBeNull();
    expect(validateWipLimit("20")).toBeNull();
    expect(validateWipLimit("")).toBe("Debe ser un número entero entre 1 y 20.");
    expect(validateWipLimit("0")).toBe("Debe ser un número entero entre 1 y 20.");
    expect(validateWipLimit("21")).toBe("Debe ser un número entero entre 1 y 20.");
    expect(validateWipLimit("4.5")).toBe("Debe ser un número entero entre 1 y 20.");
    expect(validateWipLimit("cuatro")).toBe("Debe ser un número entero entre 1 y 20.");
  });
});

describe("simulated API for the PRY-EJ samples", () => {
  const original = globalThis.fetch;
  let calls: string[] = [];
  beforeEach(() => {
    calls = [];
    globalThis.fetch = (async (url: string) => {
      calls.push(String(url));
      return { ok: true, status: 200, text: async () => JSON.stringify(board()) };
    }) as unknown as typeof fetch;
  });
  afterEach(() => {
    globalThis.fetch = original;
  });

  const sample = (today = TODAY) => createSampleTasksApi({ today });

  it("an unknown code is 404 project_not_found; a bad phase is 422 invalid_field", async () => {
    await expect(sample().board("PRY-NOPE")).rejects.toMatchObject({ status: 404, code: "project_not_found" });
    await expect(sample().board("PRY-EJ-001", 8)).rejects.toMatchObject({
      status: 422,
      code: "invalid_field",
      field: "phase",
    });
  });

  it("PRY-EJ-001 has tasks in the three columns, commitments of both weeks and a pending cause", async () => {
    const api = sample();
    const view = await api.board("PRY-EJ-001");
    expect(view).toMatchObject({
      phase: 3,
      current_phase: 3,
      week_start: WEEK,
      wip_limit: 4,
      over_limit: false,
      permissions: { can_edit: true, can_edit_wip_limit: true },
    });
    expect(view.columns.todo.length).toBeGreaterThan(0);
    expect(view.columns.in_progress.length).toBeGreaterThan(0);
    expect(view.columns.done_this_week.length).toBeGreaterThan(0);
    const commitments = [...view.columns.todo, ...view.columns.in_progress, ...view.columns.done_this_week].flatMap(
      (t) => t.commitments,
    );
    expect(commitments.some((c) => c.week_start === WEEK)).toBe(true);
    expect(commitments.some((c) => c.week_start === NEXT_WEEK)).toBe(true);
    expect(view.pending_causes).toHaveLength(1);
    expect(view.pending_causes[0]).toMatchObject({ can_record_cause: true, task_phase: 3, active: true });
    expect(view.commitment).toEqual({ total: expect.any(Number), fulfilled: expect.any(Number) });
    expect(view.commitment.total).toBeGreaterThan(0);
  });

  it("PRY-EJ-001 returns previous phases read only and future phases empty", async () => {
    const api = sample();
    const previous = await api.board("PRY-EJ-001", 2);
    expect(previous).toMatchObject({ phase: 2, current_phase: 3, over_limit: false, permissions: { can_edit: false } });
    expect(previous.columns.in_progress.length).toBeGreaterThan(0);
    for (const t of previous.columns.in_progress) {
      expect(t.permissions).toMatchObject({ can_edit: false, actions: [], can_commit_weeks: [] });
    }
    const future = await api.board("PRY-EJ-001", 4);
    expect(future).toMatchObject({
      phase: 4,
      current_phase: 3,
      over_limit: false,
      columns: { todo: [], in_progress: [], done_this_week: [] },
      permissions: { can_edit: false },
    });
  });

  it("PRY-EJ-002 is read only: no actions and every write is 403 forbidden", async () => {
    const api = sample();
    const view = await api.board("PRY-EJ-002");
    expect(view.permissions).toEqual({ can_edit: false, can_edit_wip_limit: false });
    expect(view.pending_causes.length).toBeGreaterThan(0);
    for (const p of view.pending_causes) expect(p.can_record_cause).toBe(false);
    const all = [...view.columns.todo, ...view.columns.in_progress];
    expect(all.length).toBeGreaterThan(0);
    for (const t of all) {
      expect(t.permissions).toMatchObject({ can_edit: false, actions: [], can_commit_weeks: [] });
      for (const c of t.commitments) expect(c.permissions).toEqual({ can_withdraw: false, can_record_cause: false });
    }
    const forbidden = { status: 403, code: "forbidden" };
    await expect(api.create("PRY-EJ-002", { title: "Nueva (ejemplo)" })).rejects.toMatchObject(forbidden);
    await expect(api.edit("PRY-EJ-002", all[0].id, { title: "Otra (ejemplo)" })).rejects.toMatchObject(forbidden);
    await expect(api.transition("PRY-EJ-002", all[0].id, { action: "start" })).rejects.toMatchObject(forbidden);
    await expect(api.commit("PRY-EJ-002", all[0].id, WEEK)).rejects.toMatchObject(forbidden);
    await expect(api.withdraw("PRY-EJ-002", all[0].id, WEEK)).rejects.toMatchObject(forbidden);
    await expect(api.recordCause("PRY-EJ-002", view.pending_causes[0].task_id, WEEK, "Motivo (ejemplo).")).rejects.toMatchObject(
      forbidden,
    );
    await expect(api.setWipLimit("PRY-EJ-002", 2)).rejects.toMatchObject(forbidden);
    expect((await api.board("PRY-EJ-002")).columns.todo).toHaveLength(view.columns.todo.length);
  });

  it("PRY-EJ-003 is over the WIP limit; the other samples start empty", async () => {
    const api = sample();
    const over = await api.board("PRY-EJ-003");
    expect(over).toMatchObject({ phase: 6, current_phase: 6, over_limit: true, wip_limit: 4 });
    expect(over.columns.in_progress.length).toBeGreaterThan(over.wip_limit);
    const empty = await api.board("PRY-EJ-004");
    expect(empty.columns).toEqual({ todo: [], in_progress: [], done_this_week: [] });
    expect(empty.pending_causes).toEqual([]);
    expect(empty.permissions.can_edit).toBe(true);
  });

  it("creating and editing validate like the server and show up on the board", async () => {
    const api = sample();
    await expect(api.create("PRY-EJ-004", { title: " " })).rejects.toMatchObject({
      status: 422,
      code: "invalid_field",
      field: "title",
    });
    await expect(api.create("PRY-EJ-004", { title: "Nueva tarea (ejemplo)", assignee_id: "MEM-EJ-003" })).rejects.toMatchObject(
      { status: 422, code: "invalid_field", field: "assignee_id" },
    );
    await expect(api.create("PRY-EJ-004", { title: "x".repeat(301) })).rejects.toMatchObject({ field: "title" });
    const created = await api.create("PRY-EJ-004", { title: "  Nueva tarea (ejemplo)  ", assignee_id: "MEM-EJ-002" });
    expect(created).toMatchObject({
      phase: 2,
      title: "Nueva tarea (ejemplo)",
      assignee_id: "MEM-EJ-002",
      status: "todo",
      version: 1,
      permissions: { can_edit: true, actions: ["start", "discard"], can_commit_weeks: [WEEK, NEXT_WEEK] },
      commitments: [],
    });
    expect((await api.board("PRY-EJ-004")).columns.todo.map((t) => t.id)).toContain(created.id);

    const edited = await api.edit("PRY-EJ-004", created.id, { title: "Título editado (ejemplo)", assignee_id: null });
    expect(edited).toMatchObject({ title: "Título editado (ejemplo)", assignee_id: null, version: 2 });
    await expect(api.edit("PRY-EJ-004", created.id, {})).rejects.toMatchObject({ status: 422, field: "fields" });
    await expect(api.edit("PRY-EJ-004", created.id, { title: "" })).rejects.toMatchObject({ status: 422, field: "title" });
  });

  it("transitions move the task, finish with the studio day, discard with reason and reopen same week", async () => {
    const api = sample();
    const created = await api.create("PRY-EJ-004", { title: "Tarea de prueba (ejemplo)" });
    const started = await api.transition("PRY-EJ-004", created.id, { action: "start" });
    expect(started).toMatchObject({ status: "in_progress", permissions: { actions: ["finish", "return", "discard"] } });
    const returned = await api.transition("PRY-EJ-004", created.id, { action: "return" });
    expect(returned.status).toBe("todo");
    await api.transition("PRY-EJ-004", created.id, { action: "start" });
    const finished = await api.transition("PRY-EJ-004", created.id, { action: "finish" });
    expect(finished).toMatchObject({ status: "done", completed_on: TODAY, permissions: { actions: ["reopen"] } });
    expect((await api.board("PRY-EJ-004")).columns.done_this_week.map((t) => t.id)).toContain(created.id);
    const reopened = await api.transition("PRY-EJ-004", created.id, { action: "reopen" });
    expect(reopened).toMatchObject({ status: "in_progress", completed_on: null });

    const other = await api.create("PRY-EJ-004", { title: "Otra tarea (ejemplo)" });
    await expect(api.transition("PRY-EJ-004", other.id, { action: "discard", reason: " " })).rejects.toMatchObject({
      status: 422,
      field: "reason",
    });
    const discarded = await api.transition("PRY-EJ-004", other.id, { action: "discard", reason: " Ya no hace falta (ejemplo). " });
    expect(discarded).toMatchObject({
      status: "discarded",
      discard_reason: "Ya no hace falta (ejemplo).",
      permissions: { can_edit: false, actions: [] },
    });
    const view = await api.board("PRY-EJ-004");
    expect([...view.columns.todo, ...view.columns.in_progress, ...view.columns.done_this_week].map((t) => t.id)).not.toContain(other.id);
    // `discarded` is terminal: a task already discarded rejects any transition (the earlier version of this
    // test tried `finish` on the reopened task, which is legitimately in progress; corrected, not weakened).
    await expect(api.transition("PRY-EJ-004", other.id, { action: "finish" })).rejects.toMatchObject({
      status: 409,
      code: "invalid_transition",
    });
  });

  it("commitments can be committed, withdrawn before Friday and recommitted; cause is recorded from Friday", async () => {
    const api = sample(TODAY); // Thursday
    const created = await api.create("PRY-EJ-004", { title: "Tarea comprometida (ejemplo)" });
    const committed = await api.commit("PRY-EJ-004", created.id, WEEK);
    expect(committed).toMatchObject({ task_id: created.id, week_start: WEEK, active: true, fulfilled: false });
    let view = await api.board("PRY-EJ-004");
    expect(view.columns.todo[0].commitments).toEqual([
      { week_start: WEEK, fulfilled: false, miss_cause: null, permissions: { can_withdraw: true, can_record_cause: false } },
    ]);
    expect(view.columns.todo[0].permissions.can_commit_weeks).toEqual([NEXT_WEEK]);
    expect(view.commitment).toEqual({ total: 1, fulfilled: 0 });
    await expect(api.commit("PRY-EJ-004", created.id, "2027-01-04")).rejects.toMatchObject({ status: 422, field: "week_start" });
    const withdrawn = await api.withdraw("PRY-EJ-004", created.id, WEEK);
    expect(withdrawn).toMatchObject({ active: false, week_start: WEEK });
    await expect(api.withdraw("PRY-EJ-004", created.id, WEEK)).rejects.toMatchObject({ status: 409, code: "commitment_not_active" });
    view = await api.board("PRY-EJ-004");
    expect(view.columns.todo[0].commitments).toEqual([]);
    expect(view.columns.todo[0].permissions.can_commit_weeks).toEqual([WEEK, NEXT_WEEK]);
    const recommitted = await api.commit("PRY-EJ-004", created.id, WEEK);
    expect(recommitted).toMatchObject({ active: true, version: 3 });

    await expect(api.recordCause("PRY-EJ-004", created.id, WEEK, "Motivo (ejemplo).")).rejects.toMatchObject({
      status: 409,
      code: "miss_cause_too_early",
    });
    const friday = sample("2026-12-25");
    const taskFriday = await friday.create("PRY-EJ-004", { title: "Tarea del viernes (ejemplo)" });
    await friday.commit("PRY-EJ-004", taskFriday.id, WEEK);
    await expect(friday.withdraw("PRY-EJ-004", taskFriday.id, WEEK)).rejects.toMatchObject({
      status: 409,
      code: "withdrawal_closed",
    });
    await expect(friday.recordCause("PRY-EJ-004", taskFriday.id, WEEK, " ")).rejects.toMatchObject({
      status: 422,
      field: "cause",
    });
    const recorded = await friday.recordCause("PRY-EJ-004", taskFriday.id, WEEK, "  El cliente no respondió (ejemplo).  ");
    expect(recorded).toMatchObject({
      miss_cause: "El cliente no respondió (ejemplo).",
      cause_recorded_by: "usuario-ejemplo",
      version: 2,
    });
    const fridayView = await friday.board("PRY-EJ-004");
    expect(fridayView.pending_causes).toEqual([]);
    await friday.transition("PRY-EJ-004", taskFriday.id, { action: "start" });
    await friday.transition("PRY-EJ-004", taskFriday.id, { action: "finish" });
    await expect(friday.recordCause("PRY-EJ-004", taskFriday.id, WEEK, "Otra (ejemplo).")).rejects.toMatchObject({
      code: "commitment_already_fulfilled",
    });
  });

  it("finishing before the end of the week fulfils the commitment and keeps a recorded cause", async () => {
    const friday = sample("2026-12-25");
    const created = await friday.create("PRY-EJ-004", { title: "Tarea cumplida (ejemplo)" });
    await friday.commit("PRY-EJ-004", created.id, WEEK);
    await friday.recordCause("PRY-EJ-004", created.id, WEEK, "Parecía retrasada (ejemplo).");
    await friday.transition("PRY-EJ-004", created.id, { action: "start" });
    await friday.transition("PRY-EJ-004", created.id, { action: "finish" });
    const view = await friday.board("PRY-EJ-004");
    const done = view.columns.done_this_week.find((t) => t.id === created.id)!;
    expect(done.commitments[0]).toMatchObject({
      fulfilled: true,
      miss_cause: "Parecía retrasada (ejemplo).",
      permissions: { can_withdraw: false, can_record_cause: false },
    });
    expect(view.commitment).toEqual({ total: 1, fulfilled: 1 });
  });

  it("the sample's pending cause can be recorded; the WIP limit edits between 1 and 20", async () => {
    const api = sample();
    const view = await api.board("PRY-EJ-001");
    const pending = view.pending_causes[0];
    await expect(api.recordCause("PRY-EJ-001", pending.task_id, pending.week_start, "")).rejects.toMatchObject({
      status: 422,
      field: "cause",
    });
    await expect(api.recordCause("PRY-EJ-001", pending.task_id, pending.week_start, "Motivo (ejemplo).")).resolves.toMatchObject({
      miss_cause: "Motivo (ejemplo).",
    });
    expect((await api.board("PRY-EJ-001")).pending_causes).toEqual([]);
    await expect(api.setWipLimit("PRY-EJ-001", 0)).rejects.toMatchObject({ status: 422, field: "limit" });
    await expect(api.setWipLimit("PRY-EJ-001", 21)).rejects.toMatchObject({ status: 422, field: "limit" });
    expect(await api.setWipLimit("PRY-EJ-001", 2)).toBe(2);
    const over = await api.board("PRY-EJ-001");
    expect(over.wip_limit).toBe(2);
    expect(over.over_limit).toBe(true);
  });

  it("each simulated API keeps its own state and never touches the network", async () => {
    const first = sample();
    const created = await first.create("PRY-EJ-004", { title: "Tarea local (ejemplo)" });
    expect((await sample().board("PRY-EJ-004")).columns.todo).toEqual([]);
    expect((await first.board("PRY-EJ-004")).columns.todo.map((t) => t.id)).toContain(created.id);
    await first.members();
    expect(calls).toEqual([]);
  });

  it("tasksApiFor: a PRY-EJ sample never touches the network; a real project goes through the API", async () => {
    await tasksApiFor("PRY-EJ-001").board("PRY-EJ-001");
    expect(calls).toEqual([]);
    await tasksApiFor(CODE).board(CODE);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/api\/projects\/PRY-2026-001\/tasks$/);
  });
});
