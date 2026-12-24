/**
 * RGB-40 contract of `@/components/tasks/TasksScreen` (the «Tareas y semana» tab):
 *   <TasksScreen code initialBoard members initialPhase? initialError? api? />
 *     initialBoard: TaskBoard | null (null with initialError -> error with retry; null without -> loading),
 *     members: Member[], api: TasksApi (defaults to tasksApiFor(code)).
 *
 *   - Header: «Semana del 21 al 27 de diciembre» (from week_start, UTC) and
 *     «Compromiso: N tareas · cumplidas M · lo no cumplido se registra con su causa desde el viernes».
 *   - Phase selector «Fase» 0..7, current phase by default; previous: notice + read-only; future: notice + empty.
 *   - Columns «Por hacer», «En curso» (counter `n / limit`; over_limit adds «Por encima del límite de trabajo en
 *     curso» in words and colour) and «Hecho esta semana». Empty columns say so.
 *   - Cards: title (wrap-anywhere), assignee email or «Sin responsable», «comprometida» / «comprometida la próxima
 *     semana», actions from permissions.actions (Empezar, Hecho, Volver a por hacer, Reabrir, Descartar with a
 *     required reason), commit buttons from permissions.can_commit_weeks, withdraw from can_withdraw and edit title
 *     and assignee from can_edit. All action/submit buttons include the task title in their accessible name.
 *   - «Nueva tarea» only when permissions.can_edit; «Compromisos no cumplidos» with task, phase, week and cause
 *     (required, <= 1000) editable only when can_record_cause; WIP limit 1..20 only when can_edit_wip_limit.
 *   - Every write reloads the board with api.board(code, phase). Errors next to the field (422 with field) or in an
 *     alert; the second click of a double click never fires a second action; drafts stay after a failure; focus
 *     moves to the moved card or the status notice after moving.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { TasksScreen } from "@/components/tasks/TasksScreen";
import { ApiError } from "@/lib/api";
import { addDaysIso, type Task, type TaskBoard, type TasksApi } from "@/lib/tasks";
import {
  DONE_TASK,
  IN_PROGRESS_TASK,
  TASK_MEMBERS,
  TODO_TASK,
  board,
  pendingCause,
  task,
  taskCommitment,
} from "../../helpers/task-fixtures";

const CODE = "PRY-2026-001";
const WEEK = "2026-12-21";
const NEXT_WEEK = addDaysIso(WEEK, 7);

function fakeApi(overrides: Partial<{ [K in keyof TasksApi]: jest.Mock }> = {}) {
  return {
    board: jest.fn().mockResolvedValue(board()),
    create: jest.fn().mockResolvedValue(task()),
    edit: jest.fn().mockResolvedValue(task({ version: 2 })),
    transition: jest.fn().mockResolvedValue(task()),
    commit: jest.fn().mockResolvedValue({}),
    withdraw: jest.fn().mockResolvedValue({}),
    recordCause: jest.fn().mockResolvedValue({}),
    setWipLimit: jest.fn().mockResolvedValue(4),
    members: jest.fn().mockResolvedValue(TASK_MEMBERS),
    ...overrides,
  };
}

function setup(initialBoard: TaskBoard | null = board(), api = fakeApi(), props: Partial<React.ComponentProps<typeof TasksScreen>> = {}) {
  const user = userEvent.setup();
  const view = render(
    <TasksScreen
      code={CODE}
      initialBoard={initialBoard}
      members={TASK_MEMBERS}
      api={api as unknown as TasksApi}
      {...props}
    />,
  );
  return { user, api, ...view };
}

const card = (title: string) => screen.getByRole("article", { name: `Tarea: ${title}` });
const column = (name: string) => screen.getByRole("region", { name });

describe("header and columns", () => {
  it("shows the week range from week_start and the commitment summary", () => {
    setup(board({ week_start: WEEK, commitment: { total: 2, fulfilled: 1 } }));
    expect(screen.getByRole("heading", { level: 2, name: "Semana del 21 al 27 de diciembre" })).toBeInTheDocument();
    expect(
      screen.getByText("Compromiso: 2 tareas · cumplidas 1 · lo no cumplido se registra con su causa desde el viernes"),
    ).toBeInTheDocument();
  });

  it("offers every phase 0..7 and starts on the board's current phase", () => {
    setup(board({ phase: 3, current_phase: 3 }));
    const select = screen.getByLabelText("Fase");
    expect(select).toHaveDisplayValue("3 · Anteproyecto");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "0 · Oportunidad",
      "1 · Inicio",
      "2 · Briefing y concepto",
      "3 · Anteproyecto",
      "4 · Proyecto básico",
      "5 · Proyecto de ejecución",
      "6 · Obra",
      "7 · Cierre",
    ]);
  });

  it("shows the three columns with their counts, cards and empty messages", () => {
    const b = board({
      wip_limit: 4,
      columns: {
        todo: [TODO_TASK],
        in_progress: [IN_PROGRESS_TASK, task({ id: "TSK-EJ-004", title: "Preparar la memoria (ejemplo)", status: "in_progress" })],
        done_this_week: [DONE_TASK],
      },
    });
    setup(b);
    const todo = column("Por hacer");
    expect(within(todo).getByText("1")).toBeInTheDocument();
    expect(within(todo).getByText(TODO_TASK.title)).toBeInTheDocument();
    const progress = column("En curso");
    expect(within(progress).getByText("2 / 4")).toBeInTheDocument();
    expect(within(progress).queryByText("Por encima del límite de trabajo en curso")).not.toBeInTheDocument();
    const done = column("Hecho esta semana");
    expect(within(done).getByText(DONE_TASK.title)).toBeInTheDocument();

    const empty = render(<TasksScreen code={CODE} initialBoard={board()} members={TASK_MEMBERS} api={fakeApi() as unknown as TasksApi} />);
    expect(empty.getByText("No hay tareas por hacer.")).toBeInTheDocument();
    expect(empty.getByText("No hay tareas en curso.")).toBeInTheDocument();
    expect(empty.getByText("No hay tareas hechas esta semana.")).toBeInTheDocument();
  });

  it("warns in words and colour when the WIP limit is exceeded, without blocking", async () => {
    const over = board({
      wip_limit: 1,
      over_limit: true,
      columns: {
        todo: [TODO_TASK],
        in_progress: [IN_PROGRESS_TASK, task({ id: "TSK-EJ-004", title: "Preparar la memoria (ejemplo)", status: "in_progress" })],
        done_this_week: [],
      },
    });
    const { user, api } = setup(over);
    const progress = column("En curso");
    expect(within(progress).getByText("2 / 1")).toBeInTheDocument();
    expect(within(progress).getByText("Por encima del límite de trabajo en curso")).toBeInTheDocument();
    // It only warns: the person can still create and move tasks.
    const form = screen.getByRole("form", { name: "Nueva tarea" });
    await user.type(within(form).getByLabelText("Título"), "Otra tarea (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    await waitFor(() => expect(api.create).toHaveBeenCalled());
  });
});

describe("cards, assignees and commitments", () => {
  it("shows the title, assignee email or «Sin responsable» and commitment labels", () => {
    const current = task({ id: "TSK-EJ-010", title: "Tarea comprometida (ejemplo)", commitments: [taskCommitment({ week_start: WEEK })] });
    const next = task({
      id: "TSK-EJ-011",
      title: "Tarea de la próxima semana (ejemplo)",
      assignee_id: null,
      commitments: [taskCommitment({ week_start: NEXT_WEEK, permissions: { can_withdraw: false, can_record_cause: false } })],
    });
    setup(board({ columns: { todo: [current, next], in_progress: [], done_this_week: [] } }));
    expect(within(card(current.title)).getByText("arquitecta@ejemplo.example")).toBeInTheDocument();
    expect(within(card(current.title)).getByText("comprometida")).toBeInTheDocument();
    expect(within(card(next.title)).getByText("Sin responsable")).toBeInTheDocument();
    expect(within(card(next.title)).getByText("comprometida la próxima semana")).toBeInTheDocument();
    expect(within(card(next.title)).getByText("Tarea de la próxima semana (ejemplo)")).toHaveClass("wrap-anywhere");
  });

  it("offers the actions the server allows, each named with the task title", () => {
    setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }));
    const panel = card(TODO_TASK.title);
    expect(within(panel).getByRole("button", { name: `Empezar la tarea «${TODO_TASK.title}»` })).toHaveTextContent("Empezar");
    expect(within(panel).getByRole("button", { name: `Descartar la tarea «${TODO_TASK.title}»` })).toHaveTextContent("Descartar");
    expect(within(panel).queryByRole("button", { name: /Marcar como hecha/ })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /Volver a por hacer/ })).not.toBeInTheDocument();
  });

  it("starts a task, reloads the board and moves the focus to its card in the new column", async () => {
    const moved = { ...TODO_TASK, status: "in_progress" as const, permissions: { ...TODO_TASK.permissions, actions: ["finish", "return", "discard"] as Task["permissions"]["actions"] } };
    const updated = board({ columns: { todo: [], in_progress: [moved], done_this_week: [] } });
    const api = fakeApi({ board: jest.fn().mockResolvedValue(updated) });
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }), api);
    await user.click(within(card(TODO_TASK.title)).getByRole("button", { name: `Empezar la tarea «${TODO_TASK.title}»` }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, TODO_TASK.id, { action: "start" }));
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
    expect(await screen.findByText("Tarea movida a En curso")).toBeInTheDocument();
    await waitFor(() => expect(card(TODO_TASK.title)).toHaveFocus());
    expect(within(column("En curso")).getByText(TODO_TASK.title)).toBeInTheDocument();
  });

  it("finishes, returns and reopens with their own action and message", async () => {
    const cases = [
      ["finish", IN_PROGRESS_TASK, "marcar como hecha", "Tarea marcada como hecha"],
      ["return", IN_PROGRESS_TASK, "volver a por hacer", "Tarea devuelta a Por hacer"],
      ["reopen", DONE_TASK, "reabrir", "Tarea reabierta"],
    ] as const;
    for (const [action, item, labelPart, message] of cases) {
      const initial = board({
        columns: {
          todo: [],
          in_progress: action === "finish" || action === "return" ? [item] : [],
          done_this_week: action === "reopen" ? [item] : [],
        },
      });
      const api = fakeApi({ board: jest.fn().mockResolvedValue(initial) });
      const view = setup(initial, api);
      await view.user.click(within(card(item.title)).getByRole("button", { name: new RegExp(labelPart, "i") }));
      await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, item.id, { action }));
      expect(await screen.findByText(message)).toBeInTheDocument();
      expect(api.board).toHaveBeenCalledWith(CODE, 3);
      view.unmount();
    }
  });

  it("commits for exactly the weeks the server allows and reloads", async () => {
    const onlyNext = task({
      id: "TSK-EJ-012",
      title: "Tarea con la semana actual comprometida (ejemplo)",
      permissions: { can_edit: true, actions: ["start", "discard"], can_commit_weeks: [NEXT_WEEK] },
    });
    const api = fakeApi({ board: jest.fn().mockResolvedValue(board({ columns: { todo: [onlyNext], in_progress: [], done_this_week: [] } })) });
    const { user } = setup(board({ columns: { todo: [onlyNext], in_progress: [], done_this_week: [] } }), api);
    const panel = card(onlyNext.title);
    expect(
      within(panel).queryByRole("button", { name: `Comprometer para esta semana la tarea «${onlyNext.title}»` }),
    ).not.toBeInTheDocument();
    await user.click(
      within(panel).getByRole("button", { name: `Comprometer para la próxima semana la tarea «${onlyNext.title}»` }),
    );
    await waitFor(() => expect(api.commit).toHaveBeenCalledWith(CODE, onlyNext.id, NEXT_WEEK));
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
    expect(await screen.findByText("Tarea comprometida")).toBeInTheDocument();
  });

  it("withdraws only commitments whose can_withdraw is true", async () => {
    const withdrawable = task({
      id: "TSK-EJ-013",
      title: "Tarea retirable (ejemplo)",
      commitments: [taskCommitment({ week_start: WEEK, permissions: { can_withdraw: true, can_record_cause: false } })],
    });
    const locked = task({
      id: "TSK-EJ-014",
      title: "Tarea no retirable (ejemplo)",
      commitments: [taskCommitment({ week_start: NEXT_WEEK, permissions: { can_withdraw: false, can_record_cause: false } })],
    });
    const current = board({ columns: { todo: [withdrawable, locked], in_progress: [], done_this_week: [] } });
    const api = fakeApi({ board: jest.fn().mockResolvedValue(current) });
    const { user } = setup(current, api);
    const withdraw = within(card(withdrawable.title)).getByRole("button", {
      name: `Retirar el compromiso de esta semana de la tarea «${withdrawable.title}»`,
    });
    expect(
      within(card(locked.title)).queryByRole("button", { name: /Retirar el compromiso/ }),
    ).not.toBeInTheDocument();
    await user.click(withdraw);
    await waitFor(() => expect(api.withdraw).toHaveBeenCalledWith(CODE, withdrawable.id, WEEK));
    expect(await screen.findByText("Compromiso retirado")).toBeInTheDocument();
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
  });

  it("discards with a required reason, preserving the text on a field error and reloading on success", async () => {
    const initial = board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } });
    const api = fakeApi({
      transition: jest
        .fn()
        .mockRejectedValueOnce(new ApiError(422, "invalid_field", "El campo «Motivo» no es válido: es obligatorio.", "reason")),
      board: jest.fn().mockResolvedValue(board()),
    });
    const { user } = setup(initial, api);
    const panel = card(TODO_TASK.title);
    await user.click(within(panel).getByRole("button", { name: `Descartar la tarea «${TODO_TASK.title}»` }));
    const form = within(panel).getByRole("form", { name: `Descartar tarea «${TODO_TASK.title}»` });
    const reason = within(form).getByLabelText(/Motivo del descarte/);
    await user.click(within(form).getByRole("button", { name: "Confirmar descarte" }));
    expect(within(form).getByText("El motivo es obligatorio.")).toBeInTheDocument();
    expect(api.transition).not.toHaveBeenCalled();
    await user.type(reason, "  Ya no hace falta (ejemplo).  ");
    await user.click(within(form).getByRole("button", { name: "Confirmar descarte" }));
    await waitFor(() =>
      expect(api.transition).toHaveBeenCalledWith(CODE, TODO_TASK.id, {
        action: "discard",
        reason: "Ya no hace falta (ejemplo).",
      }),
    );
    expect(reason).toHaveValue("  Ya no hace falta (ejemplo).  ");
    await waitFor(() => expect(reason).toHaveAttribute("aria-invalid", "true"));
    expect(api.board).not.toHaveBeenCalled();

    await user.click(within(form).getByRole("button", { name: "Confirmar descarte" }));
    await waitFor(() => expect(api.board).toHaveBeenCalledWith(CODE, 3));
    expect(await screen.findByText("Tarea descartada")).toBeInTheDocument();
  });

  it("cancels a discard and brings the focus back to its action", async () => {
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }));
    const panel = card(TODO_TASK.title);
    const discard = within(panel).getByRole("button", { name: `Descartar la tarea «${TODO_TASK.title}»` });
    await user.click(discard);
    const form = within(panel).getByRole("form", { name: `Descartar tarea «${TODO_TASK.title}»` });
    expect(within(form).getByLabelText(/Motivo del descarte/)).toHaveFocus();
    await user.click(within(form).getByRole("button", { name: "Cancelar" }));
    expect(discard).toHaveFocus();
    expect(within(panel).queryByRole("form", { name: `Descartar tarea «${TODO_TASK.title}»` })).not.toBeInTheDocument();
  });

  it("edits title and assignee, sends only changes and keeps the drafts on an error", async () => {
    const initial = board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } });
    const edited = task({ title: "Título corregido (ejemplo)", assignee_id: null, version: 2 });
    const api = fakeApi({
      edit: jest
        .fn()
        .mockRejectedValueOnce(new ApiError(422, "invalid_field", "El campo «Título» no es válido: es obligatorio.", "title"))
        .mockResolvedValue(edited),
      board: jest.fn().mockResolvedValue(board({ columns: { todo: [edited], in_progress: [], done_this_week: [] } })),
    });
    const { user } = setup(initial, api);
    await user.click(within(card(TODO_TASK.title)).getByRole("button", { name: `Editar la tarea «${TODO_TASK.title}»` }));
    const form = screen.getByRole("form", { name: `Editar tarea «${TODO_TASK.title}»` });
    const title = within(form).getByLabelText("Título");
    const assignee = within(form).getByLabelText("Responsable");
    expect(title).toHaveValue(TODO_TASK.title);
    expect(assignee).toHaveDisplayValue("arquitecta@ejemplo.example");
    const options = within(assignee).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Sin responsable", "arquitecta@ejemplo.example", "tecnico@ejemplo.example"]);
    await user.clear(title);
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(within(form).getByText("El título es obligatorio.")).toBeInTheDocument();
    expect(api.edit).not.toHaveBeenCalled();
    await user.type(title, "  Título corregido (ejemplo)  ");
    await user.selectOptions(assignee, "");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() =>
      expect(api.edit).toHaveBeenCalledWith(CODE, TODO_TASK.id, {
        title: "Título corregido (ejemplo)",
        assignee_id: null,
      }),
    );
    expect(title).toHaveValue("  Título corregido (ejemplo)  ");
    await waitFor(() => expect(title).toHaveAttribute("aria-invalid", "true"));
    expect(api.board).not.toHaveBeenCalled();

    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(api.board).toHaveBeenCalledWith(CODE, 3));
    expect(await screen.findByText("Tarea actualizada")).toBeInTheDocument();
    expect(card("Título corregido (ejemplo)")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: `Editar tarea «${TODO_TASK.title}»` })).not.toBeInTheDocument();
  });

  it("does not send an action or a form twice on a double click or while pending", async () => {
    let release!: (value: Task) => void;
    const api = fakeApi({
      transition: jest.fn(() => new Promise<Task>((resolve) => (release = resolve))),
      board: jest.fn().mockResolvedValue(board()),
    });
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }), api);
    const start = within(card(TODO_TASK.title)).getByRole("button", { name: `Empezar la tarea «${TODO_TASK.title}»` });
    fireEvent.click(start, { detail: 2 });
    expect(api.transition).not.toHaveBeenCalled();
    await user.click(start);
    fireEvent.click(start);
    fireEvent.click(start, { detail: 2 });
    expect(api.transition).toHaveBeenCalledTimes(1);
    release(TODO_TASK);
    await waitFor(() => expect(api.board).toHaveBeenCalled());

    const create = screen.getByRole("form", { name: "Nueva tarea" });
    const title = within(create).getByLabelText("Título");
    await user.type(title, "Tarea doble (ejemplo)");
    const submit = within(create).getByRole("button", { name: "Crear tarea" });
    fireEvent.click(submit, { detail: 2 });
    expect(api.create).not.toHaveBeenCalled();
  });
});

describe("new task", () => {
  it("offers non-revoked members, validates the title and creates with trimmed text then reloads", async () => {
    const created = task({ id: "TSK-EJ-020", title: "Nueva tarea (ejemplo)", assignee_id: "MEM-EJ-002", version: 1 });
    const api = fakeApi({
      create: jest.fn().mockResolvedValue(created),
      board: jest.fn().mockResolvedValue(board({ columns: { todo: [created], in_progress: [], done_this_week: [] } })),
    });
    const { user } = setup(board(), api);
    const form = screen.getByRole("form", { name: "Nueva tarea" });
    expect(within(form).getByLabelText("Título")).toHaveValue("");
    const options = within(within(form).getByLabelText("Responsable"))
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(options).toEqual(["Sin responsable", "arquitecta@ejemplo.example", "tecnico@ejemplo.example"]);
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    expect(within(form).getByText("El título es obligatorio.")).toBeInTheDocument();
    expect(api.create).not.toHaveBeenCalled();
    await user.type(within(form).getByLabelText("Título"), "  Nueva tarea (ejemplo)  ");
    await user.selectOptions(within(form).getByLabelText("Responsable"), "MEM-EJ-002");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(CODE, { title: "Nueva tarea (ejemplo)", assignee_id: "MEM-EJ-002" }),
    );
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
    expect(await screen.findByText("Tarea creada")).toBeInTheDocument();
    expect(within(form).getByLabelText("Título")).toHaveValue("");
    expect(card("Nueva tarea (ejemplo)")).toBeInTheDocument();
  });

  it("omits the assignee when «Sin responsable» and shows a 422 next to the field", async () => {
    const message = "El campo «Título» no es válido: es obligatorio.";
    const api = fakeApi({
      create: jest
        .fn()
        .mockRejectedValueOnce(new ApiError(422, "invalid_field", message, "title"))
        .mockResolvedValue(task({ id: "TSK-EJ-021", title: "Sin responsable (ejemplo)", assignee_id: null })),
    });
    const { user } = setup(board(), api);
    const form = screen.getByRole("form", { name: "Nueva tarea" });
    const title = within(form).getByLabelText("Título");
    await user.type(title, "  Sin responsable (ejemplo)  ");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    await waitFor(() => expect(title).toHaveAttribute("aria-invalid", "true"));
    expect(title).toHaveAccessibleDescription(expect.stringContaining(message));
    expect(within(form).queryByRole("alert")).not.toBeInTheDocument();
    expect(title).toHaveValue("  Sin responsable (ejemplo)  ");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    await waitFor(() => expect(api.create).toHaveBeenLastCalledWith(CODE, { title: "Sin responsable (ejemplo)" }));
  });

  it("shows a 403 in an alert and keeps what the person wrote", async () => {
    const message = "No tienes permiso para modificar las tareas ni los compromisos de este proyecto.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", message)) });
    const { user } = setup(board(), api);
    const form = screen.getByRole("form", { name: "Nueva tarea" });
    const title = within(form).getByLabelText("Título");
    await user.type(title, "Tarea rechazada (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
    expect(title).toHaveValue("Tarea rechazada (ejemplo)");
  });

  it("is hidden for a read-only board", () => {
    setup(board({ permissions: { can_edit: false, can_edit_wip_limit: true } }));
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
  });
});

describe("pending miss causes", () => {
  it("shows task, phase and week and records a trimmed cause then reloads", async () => {
    const item = pendingCause();
    const api = fakeApi({ board: jest.fn().mockResolvedValue(board({ pending_causes: [] })) });
    const { user } = setup(board({ pending_causes: [item] }), api);
    const block = within(screen.getByRole("region", { name: "Compromisos no cumplidos" })).getByRole("listitem");
    expect(block).toHaveTextContent(item.task_title);
    expect(block).toHaveTextContent("Fase 3 · Anteproyecto");
    expect(block).toHaveTextContent("Semana del 14 al 20 de diciembre");
    const form = within(block).getByRole("form", { name: `Registrar motivo de «${item.task_title}»` });
    const cause = within(form).getByLabelText(/Motivo de incumplimiento/);
    await user.click(within(form).getByRole("button", { name: "Registrar motivo" }));
    expect(within(form).getByText("El motivo de incumplimiento es obligatorio.")).toBeInTheDocument();
    expect(api.recordCause).not.toHaveBeenCalled();
    await user.type(cause, "  El cliente no envió la documentación (ejemplo).  ");
    await user.click(within(form).getByRole("button", { name: "Registrar motivo" }));
    await waitFor(() =>
      expect(api.recordCause).toHaveBeenCalledWith(
        CODE,
        item.task_id,
        item.week_start,
        "El cliente no envió la documentación (ejemplo).",
      ),
    );
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
    expect(await screen.findByText("Motivo de incumplimiento registrado")).toBeInTheDocument();
    expect(screen.getByText("No hay compromisos incumplidos pendientes de motivo.")).toBeInTheDocument();
  });

  it("places a 422 cause error next to the field and preserves the text", async () => {
    const message = "El campo «Motivo de incumplimiento» no es válido: admite como máximo 1000 caracteres.";
    const item = pendingCause();
    const api = fakeApi({ recordCause: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "cause")) });
    const { user } = setup(board({ pending_causes: [item] }), api);
    const form = screen.getByRole("form", { name: `Registrar motivo de «${item.task_title}»` });
    const cause = within(form).getByLabelText(/Motivo de incumplimiento/);
    await user.type(cause, "Texto conservado (ejemplo).");
    await user.click(within(form).getByRole("button", { name: "Registrar motivo" }));
    await waitFor(() => expect(cause).toHaveAttribute("aria-invalid", "true"));
    expect(cause).toHaveAccessibleDescription(expect.stringContaining(message));
    expect(cause).toHaveValue("Texto conservado (ejemplo).");
    expect(api.board).not.toHaveBeenCalled();
  });

  it("a 409 from the server is shown in an alert", async () => {
    const message = "El compromiso está retirado: no está activo.";
    const item = pendingCause();
    const api = fakeApi({ recordCause: jest.fn().mockRejectedValue(new ApiError(409, "commitment_not_active", message)) });
    const { user } = setup(board({ pending_causes: [item] }), api);
    const form = screen.getByRole("form", { name: `Registrar motivo de «${item.task_title}»` });
    await user.type(within(form).getByLabelText(/Motivo de incumplimiento/), "Motivo (ejemplo).");
    await user.click(within(form).getByRole("button", { name: "Registrar motivo" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
    expect(within(form).getByLabelText(/Motivo de incumplimiento/)).toHaveValue("Motivo (ejemplo).");
  });

  it("without can_record_cause it is read only; an empty list says so", () => {
    const readOnly = pendingCause({ can_record_cause: false });
    const view = setup(board({ pending_causes: [readOnly] }));
    const block = within(screen.getByRole("region", { name: "Compromisos no cumplidos" })).getByRole("listitem");
    expect(block).toHaveTextContent(readOnly.task_title);
    expect(within(block).queryByRole("textbox")).not.toBeInTheDocument();
    expect(within(block).getByText("Solo el equipo que edita el proyecto puede registrar el motivo.")).toBeInTheDocument();
    view.unmount();
    setup(board({ pending_causes: [] }));
    expect(screen.getByText("No hay compromisos incumplidos pendientes de motivo.")).toBeInTheDocument();
  });
});

describe("WIP limit", () => {
  it("shows the current limit and edits it between 1 and 20 only when allowed", async () => {
    const api = fakeApi({
      setWipLimit: jest.fn().mockResolvedValue(6),
      board: jest.fn().mockResolvedValue(board({ wip_limit: 6 })),
    });
    const { user } = setup(board({ wip_limit: 4 }), api);
    const form = screen.getByRole("form", { name: "Editar límite de trabajo en curso" });
    const input = within(form).getByLabelText("Límite de trabajo en curso");
    expect(input).toHaveValue(4);
    await user.clear(input);
    await user.type(input, "0");
    await user.click(within(form).getByRole("button", { name: "Guardar límite" }));
    expect(within(form).getByText("Debe ser un número entero entre 1 y 20.")).toBeInTheDocument();
    expect(api.setWipLimit).not.toHaveBeenCalled();
    await user.clear(input);
    await user.type(input, "6");
    await user.click(within(form).getByRole("button", { name: "Guardar límite" }));
    await waitFor(() => expect(api.setWipLimit).toHaveBeenCalledWith(CODE, 6));
    expect(api.board).toHaveBeenCalledWith(CODE, 3);
    expect(await screen.findByText("Límite de trabajo en curso actualizado")).toBeInTheDocument();
    expect(screen.getByLabelText("Límite de trabajo en curso")).toHaveValue(6);
  });

  it("places a 422 limit error next to the field and preserves the value", async () => {
    const message = "El campo «Límite WIP» no es válido: debe ser un número entero entre 1 y 20.";
    const api = fakeApi({ setWipLimit: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "limit")) });
    const { user } = setup(board({ wip_limit: 4 }), api);
    const form = screen.getByRole("form", { name: "Editar límite de trabajo en curso" });
    const input = within(form).getByLabelText("Límite de trabajo en curso");
    await user.clear(input);
    await user.type(input, "5");
    await user.click(within(form).getByRole("button", { name: "Guardar límite" }));
    await waitFor(() => expect(input).toHaveAttribute("aria-invalid", "true"));
    expect(input).toHaveAccessibleDescription(expect.stringContaining(message));
    expect(input).toHaveValue(5);
  });

  it("is read only without can_edit_wip_limit", () => {
    setup(board({ wip_limit: 4, permissions: { can_edit: true, can_edit_wip_limit: false } }));
    expect(screen.queryByRole("form", { name: "Editar límite de trabajo en curso" })).not.toBeInTheDocument();
    expect(screen.getByText("Límite de trabajo en curso: 4")).toBeInTheDocument();
  });
});

describe("phases, loading and errors", () => {
  it("loads another phase on change; a previous phase is read only with a notice", async () => {
    const previous = board({
      phase: 2,
      current_phase: 3,
      permissions: { can_edit: false, can_edit_wip_limit: true },
      columns: {
        todo: [],
        in_progress: [
          task({
            id: "TSK-EJ-OLD",
            title: "Tarea de la fase anterior (ejemplo)",
            phase: 2,
            status: "in_progress",
            permissions: { can_edit: false, actions: [], can_commit_weeks: [] },
          }),
        ],
        done_this_week: [],
      },
    });
    let resolve!: (value: TaskBoard) => void;
    const api = fakeApi({ board: jest.fn(() => new Promise<TaskBoard>((r) => (resolve = r))) });
    const { user } = setup(board(), api);
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    expect(screen.getByRole("status", { name: "Cargando las tareas…" })).toBeInTheDocument();
    expect(api.board).toHaveBeenCalledWith(CODE, 2);
    resolve(previous);
    expect(await screen.findByText("Fase anterior: las tareas y los compromisos de esta fase son de solo lectura.")).toBeInTheDocument();
    expect(screen.getByText("Tarea de la fase anterior (ejemplo)")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(within(card("Tarea de la fase anterior (ejemplo)")).queryByRole("button")).not.toBeInTheDocument();
  });

  it("a future phase is empty with a notice", async () => {
    const future = board({
      phase: 4,
      current_phase: 3,
      permissions: { can_edit: false, can_edit_wip_limit: true },
      columns: { todo: [], in_progress: [], done_this_week: [] },
    });
    const api = fakeApi({ board: jest.fn().mockResolvedValue(future) });
    const { user } = setup(board(), api);
    await user.selectOptions(screen.getByLabelText("Fase"), "4");
    expect(await screen.findByText("Fase futura: todavía no hay tareas en esta fase.")).toBeInTheDocument();
    expect(screen.getAllByText("No hay tareas por hacer.")).toHaveLength(1);
    expect(screen.getByText("No hay tareas en curso.")).toBeInTheDocument();
    expect(screen.getByText("No hay tareas hechas esta semana.")).toBeInTheDocument();
  });

  it("a failed phase load shows the server's message with retry, and retry succeeds", async () => {
    const api = fakeApi({
      board: jest
        .fn()
        .mockRejectedValueOnce(new ApiError(500, "boom", "El servidor falló."))
        .mockResolvedValueOnce(board({ phase: 2, current_phase: 3, permissions: { can_edit: false, can_edit_wip_limit: false } })),
    });
    const { user } = setup(board(), api);
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    expect(await screen.findByRole("alert")).toHaveTextContent("El servidor falló.");
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(api.board).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("heading", { level: 2, name: /Semana del/ })).toBeInTheDocument();
  });

  it("shows an error with retry when the initial board could not be loaded, and can recover", async () => {
    const api = fakeApi({ board: jest.fn().mockResolvedValue(board({ phase: 3 })) });
    const { user } = setup(null, api, { initialError: "No se pudo cargar el tablero.", initialPhase: 3 });
    expect(screen.getByRole("alert")).toHaveTextContent("No se pudo cargar el tablero.");
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(api.board).toHaveBeenCalledWith(CODE, 3));
    expect(await screen.findByRole("heading", { level: 2, name: "Semana del 21 al 27 de diciembre" })).toBeInTheDocument();
  });

  it("shows loading while there is no initial board", () => {
    setup(null, fakeApi(), { initialPhase: 3 });
    expect(screen.getByRole("status", { name: "Cargando las tareas…" })).toBeInTheDocument();
  });
});

describe("accessibility", () => {
  it("has no axe violations with tasks, commitments, forms, pending causes and the WIP limit", async () => {
    const rich = board({
      week_start: WEEK,
      commitment: { total: 2, fulfilled: 1 },
      columns: {
        todo: [
          task({
            id: "TSK-EJ-001",
            title: "Revisar la memoria del proyecto (ejemplo)",
            commitments: [taskCommitment({ week_start: WEEK })],
          }),
        ],
        in_progress: [IN_PROGRESS_TASK],
        done_this_week: [DONE_TASK],
      },
      pending_causes: [pendingCause()],
    });
    const { container } = setup(rich);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("keeps long titles wrapped and the layout without fixed widths (320 px)", () => {
    const long = "Informe muy largo sin espacios " + "x".repeat(220) + " (ejemplo)";
    const item = task({ id: "TSK-EJ-LONG", title: long });
    const { container } = setup(board({ columns: { todo: [item], in_progress: [], done_this_week: [] } }));
    expect(within(card(long)).getByText(long)).toHaveClass("wrap-anywhere");
    const root = container.firstElementChild as HTMLElement;
    expect(root).toHaveClass("min-w-0");
    expect(screen.getByRole("region", { name: "Por hacer" })).toHaveClass("min-w-0");
  });
});
