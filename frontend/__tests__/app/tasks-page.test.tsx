/**
 * RGB-40 · `app/projects/[code]/tasks/page.tsx` (default export, plus `metadata`):
 *   title = project name, description «<code> · Tareas y semana», metadata title «Tareas y semana»,
 *   unknown project -> notFound().
 *   It reads, on the server and through tasksApiFor(code): the task board of the current phase and the
 *   study members, and renders `TasksScreen`.
 *   - Board failing: «No se pudo cargar el tablero de tareas.» plus the reason; the page head stays.
 *   - Members failing: the board still shows (assignees then read «Persona desconocida»).
 *   - A PRY-EJ sample uses the simulated API: never the network.
 */
import { render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import TasksPage, { metadata } from "@/app/projects/[code]/tasks/page";
import {
  DONE_TASK,
  IN_PROGRESS_TASK,
  TASK_MEMBERS,
  TODO_TASK,
  board,
  pendingCause,
} from "../helpers/task-fixtures";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-2026-001/tasks",
  useRouter: () => ({ refresh: jest.fn() }),
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

type Reply = { ok: boolean; status: number; text: () => Promise<string> };
const reply = (status: number, body: unknown): Reply => ({
  ok: status >= 200 && status < 300,
  status,
  text: async () => JSON.stringify(body),
});
const page = (code: string) => TasksPage({ params: Promise.resolve({ code }) });

let original: typeof fetch;
let calls: { url: string; method: string }[] = [];
beforeEach(() => {
  original = globalThis.fetch;
  calls = [];
});
afterEach(() => {
  jest.useRealTimers();
  globalThis.fetch = original;
});

function stubApi({
  project = reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: 3 }),
  tasks = reply(
    200,
    board({
      phase: 3,
      current_phase: 3,
      week_start: "2026-12-21",
      wip_limit: 4,
      columns: { todo: [TODO_TASK], in_progress: [IN_PROGRESS_TASK], done_this_week: [DONE_TASK] },
      commitment: { total: 2, fulfilled: 1 },
      pending_causes: [pendingCause()],
    }),
  ),
  members = reply(200, { members: TASK_MEMBERS }),
}: Partial<Record<"project" | "tasks" | "members", Reply>> = {}) {
  globalThis.fetch = (async (url: string, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    calls.push({ url: String(url), method: init?.method ?? "GET" });
    if (path === "/api/members") return members;
    if (path.endsWith("/tasks")) return tasks;
    if (path === "/api/projects/PRY-2026-001") return project;
    return reply(404, { detail: { code: "project_not_found", message: "No existe el proyecto." } });
  }) as unknown as typeof fetch;
}

describe("/projects/[code]/tasks", () => {
  it("shows the project, its task board and the members read from the API", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    const paths = calls.map((call) => `${call.method} ${new URL(call.url).pathname}`);
    for (const path of [
      "GET /api/projects/PRY-2026-001",
      "GET /api/projects/PRY-2026-001/tasks",
      "GET /api/members",
    ]) {
      expect(paths).toContain(path);
    }
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
    expect(screen.getByText("PRY-2026-001 · Tareas y semana")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Semana del 21 al 27 de diciembre" })).toBeInTheDocument();
    expect(
      screen.getByText("Compromiso: 2 tareas · cumplidas 1 · lo no cumplido se registra con su causa desde el viernes"),
    ).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Por hacer" })).getByText(TODO_TASK.title)).toBeInTheDocument();
  });

  it("paints the three columns and the pending miss cause from the board JSON", async () => {
    stubApi();
    render(await page("PRY-2026-001"));
    expect(within(screen.getByRole("region", { name: "Por hacer" })).getByText(TODO_TASK.title)).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "En curso" })).getByText(IN_PROGRESS_TASK.title),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "Hecho esta semana" })).getByText(DONE_TASK.title),
    ).toBeInTheDocument();
    const pending = screen.getByRole("region", { name: "Compromisos no cumplidos" });
    expect(within(pending).getByText(pendingCause().task_title)).toBeInTheDocument();
    expect(within(pending).getByRole("form", { name: `Registrar motivo de «${pendingCause().task_title}»` })).toBeInTheDocument();
  });

  it("has the page title «Tareas y semana»", () => {
    expect(metadata.title).toBe("Tareas y semana");
  });

  it("a failing board shows the reason and the page head stays", async () => {
    stubApi({ tasks: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("No se pudo cargar el tablero de tareas.");
    expect(alert).toHaveTextContent("El servidor falló.");
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Test house" })).toBeInTheDocument();
  });

  it("failing members do not hide the board; assignees read «Persona desconocida»", async () => {
    stubApi({ members: reply(500, { detail: { code: "boom", message: "El servidor falló." } }) });
    render(await page("PRY-2026-001"));
    expect(screen.getByRole("region", { name: "Por hacer" })).toHaveTextContent(TODO_TASK.title);
    expect(within(screen.getByRole("region", { name: "Por hacer" })).getByText("Persona desconocida")).toBeInTheDocument();
  });

  it("a project that does not exist is a 404", async () => {
    globalThis.fetch = (async () =>
      reply(404, { detail: { code: "project_not_found", message: "No existe." } })) as unknown as typeof fetch;
    await expect(page("PRY-NOPE")).rejects.toThrow("NEXT_NOT_FOUND");
  });

  // The simulated API reads today's date: pin it, because this week's misses only show from Friday.
  it.each([
    { day: "Thursday", now: new Date(2026, 11, 24, 12), pendingTitles: ["Cerrar el levantamiento topográfico (ejemplo)"] },
    {
      day: "Friday",
      now: new Date(2026, 11, 25, 12),
      pendingTitles: ["Cerrar el levantamiento topográfico (ejemplo)", "Revisar la memoria del proyecto (ejemplo)"],
    },
  ])("a PRY-EJ sample uses the simulated API with no network: board and pending causes on $day", async ({ now, pendingTitles }) => {
    jest.useFakeTimers({ now, advanceTimers: true });
    stubApi();
    render(await page("PRY-EJ-001"));
    expect(calls).toEqual([]);
    expect(screen.getByRole("heading", { level: 1, name: "Vivienda unifamiliar (ejemplo)" })).toBeInTheDocument();
    expect(screen.getByText("PRY-EJ-001 · Tareas y semana")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /^Semana del / })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Por hacer" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "En curso" })).toHaveTextContent("3 / 4");
    const pending = screen.getByRole("region", { name: "Compromisos no cumplidos" });
    expect(within(pending).getAllByRole("heading", { level: 3 }).map((title) => title.textContent)).toEqual(pendingTitles);
  });

  it("PRY-EJ-002 is read only: no write forms and the WIP limit cannot be changed", async () => {
    render(await page("PRY-EJ-002"));
    expect(screen.queryByRole("button", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cambiar límite" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "En curso" })).getByText("1 / 4")).toBeInTheDocument();
  });

  it("no accessibility violations", async () => {
    stubApi();
    const { container } = render(<main>{await page("PRY-2026-001")}</main>);
    expect(await axe(container)).toHaveNoViolations();
  });
});
