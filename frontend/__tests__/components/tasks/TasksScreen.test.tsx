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
 *     On sight only the main action (start, finish or reopen); the rest behind «Más acciones» (aria-expanded,
 *     Escape closes it and returns the focus).
 *   - Above the board: «Compromisos no cumplidos» (only when there is any) with task, phase, week and cause
 *     (required, <= 1000) editable only when can_record_cause; and a «Nueva tarea» button that unfolds the form,
 *     only when permissions.can_edit. The WIP limit 1..20 is edited inside «En curso» behind «Cambiar límite»,
 *     only when can_edit_wip_limit.
 *   - Every write reloads the board with api.board(code, phase). Errors next to the field (422 with field) or in an
 *     alert; the second click of a double click never fires a second action; drafts stay after a failure; focus
 *     moves to the moved card or the status notice after moving.
 *   - A saved write whose reload fails is never shown as an error: the form closes and the screen says «Se guardó,
 *     pero no se pudo actualizar el tablero.» with «Actualizar», which only reloads.
 *   - Only the answer to the last request, for the last chosen phase, is painted. The phase selector never leaves.
 */
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
type User = ReturnType<typeof userEvent.setup>;
const moreButton = (title: string) =>
  within(card(title)).getByRole("button", { name: `Más acciones de la tarea «${title}»` });
const openMore = (user: User, title: string) => user.click(moreButton(title));

async function openNewTask(user: User) {
  await user.click(screen.getByRole("button", { name: "Nueva tarea" }));
  return screen.getByRole("form", { name: "Nueva tarea" });
}

async function openWipLimit(user: User) {
  await user.click(within(column("En curso")).getByRole("button", { name: "Cambiar límite" }));
  return within(column("En curso")).getByRole("form", { name: "Editar límite de trabajo en curso" });
}

/** A promise settled by hand, to decide the order in which the answers arrive. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}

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
    const form = await openNewTask(user);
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

  it("offers the actions the server allows, each named with the task title", async () => {
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }));
    const panel = card(TODO_TASK.title);
    expect(within(panel).getByRole("button", { name: `Empezar la tarea «${TODO_TASK.title}»` })).toHaveTextContent("Empezar");
    await openMore(user, TODO_TASK.title);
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
      if (action === "return") await openMore(view.user, item.title);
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
    await openMore(user, onlyNext.title);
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
    await openMore(user, withdrawable.title);
    await openMore(user, locked.title);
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
    await openMore(user, TODO_TASK.title);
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

  it("cancels a discard and brings the focus back to «Más acciones»", async () => {
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }));
    const panel = card(TODO_TASK.title);
    await openMore(user, TODO_TASK.title);
    await user.click(within(panel).getByRole("button", { name: `Descartar la tarea «${TODO_TASK.title}»` }));
    const form = within(panel).getByRole("form", { name: `Descartar tarea «${TODO_TASK.title}»` });
    expect(within(form).getByLabelText(/Motivo del descarte/)).toHaveFocus();
    await user.click(within(form).getByRole("button", { name: "Cancelar" }));
    expect(moreButton(TODO_TASK.title)).toHaveFocus();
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
    await openMore(user, TODO_TASK.title);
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

    const create = await openNewTask(user);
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
    const form = await openNewTask(user);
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
    // Folded and clean: opening it again starts a new task.
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(card("Nueva tarea (ejemplo)")).toHaveFocus();
    expect(within(await openNewTask(user)).getByLabelText("Título")).toHaveValue("");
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
    const form = await openNewTask(user);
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
    const form = await openNewTask(user);
    const title = within(form).getByLabelText("Título");
    await user.type(title, "Tarea rechazada (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
    expect(title).toHaveValue("Tarea rechazada (ejemplo)");
  });

  it("is hidden for a read-only board", () => {
    setup(board({ permissions: { can_edit: false, can_edit_wip_limit: true } }));
    expect(screen.queryByRole("button", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
  });

  it("sits above the board, folded; it unfolds on its title and keeps the draft when folded again", async () => {
    const { user } = setup(board());
    const toggle = screen.getByRole("button", { name: "Nueva tarea" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(toggle.compareDocumentPosition(column("Por hacer")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const form = await openNewTask(user);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(form).getByLabelText("Título")).toHaveFocus();
    await user.type(within(form).getByLabelText("Título"), "A medias (ejemplo)");
    await user.click(toggle);
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(within(await openNewTask(user)).getByLabelText("Título")).toHaveValue("A medias (ejemplo)");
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
    expect(screen.queryByRole("region", { name: "Compromisos no cumplidos" })).not.toBeInTheDocument();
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

  it("without can_record_cause it is read only; it sits above the board and only when there is any", () => {
    const readOnly = pendingCause({ can_record_cause: false });
    const view = setup(board({ pending_causes: [readOnly] }));
    const block = within(screen.getByRole("region", { name: "Compromisos no cumplidos" })).getByRole("listitem");
    expect(block).toHaveTextContent(readOnly.task_title);
    expect(within(block).queryByRole("textbox")).not.toBeInTheDocument();
    expect(within(block).getByText("Solo el equipo que edita el proyecto puede registrar el motivo.")).toBeInTheDocument();
    expect(block.compareDocumentPosition(column("Por hacer")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    view.unmount();
    setup(board({ pending_causes: [] }));
    expect(screen.queryByText("Compromisos no cumplidos")).not.toBeInTheDocument();
  });
});

describe("WIP limit", () => {
  it("shows the current limit and edits it between 1 and 20 only when allowed", async () => {
    const api = fakeApi({
      setWipLimit: jest.fn().mockResolvedValue(6),
      board: jest.fn().mockResolvedValue(board({ wip_limit: 6 })),
    });
    const { user } = setup(board({ wip_limit: 4 }), api);
    const form = await openWipLimit(user);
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
    expect(within(column("En curso")).getByText("0 / 6")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Editar límite de trabajo en curso" })).not.toBeInTheDocument();
    expect(within(await openWipLimit(user)).getByLabelText("Límite de trabajo en curso")).toHaveValue(6);
  });

  it("places a 422 limit error next to the field and preserves the value", async () => {
    const message = "El campo «Límite WIP» no es válido: debe ser un número entero entre 1 y 20.";
    const api = fakeApi({ setWipLimit: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "limit")) });
    const { user } = setup(board({ wip_limit: 4 }), api);
    const form = await openWipLimit(user);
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
    expect(screen.queryByRole("button", { name: "Cambiar límite" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Editar límite de trabajo en curso" })).not.toBeInTheDocument();
    expect(within(column("En curso")).getByText("0 / 4")).toBeInTheDocument();
  });
});

describe("«Más acciones»", () => {
  const both = task({
    id: "TSK-EJ-030",
    title: "Tarea con dos compromisos (ejemplo)",
    status: "in_progress",
    permissions: { can_edit: true, actions: ["finish", "return", "discard"], can_commit_weeks: [] },
    commitments: [taskCommitment({ week_start: WEEK }), taskCommitment({ week_start: NEXT_WEEK })],
  });
  const oneTask = (item: Task) => board({ columns: { todo: [], in_progress: [item], done_this_week: [] } });

  it("shows only the main action until it is unfolded", async () => {
    const { user } = setup(oneTask(both));
    const visible = () => within(card(both.title)).getAllByRole("button").map((b) => b.textContent);
    expect(visible()).toEqual(["Hecho", "Más acciones"]);
    expect(moreButton(both.title)).toHaveAttribute("aria-expanded", "false");
    await openMore(user, both.title);
    expect(moreButton(both.title)).toHaveAttribute("aria-expanded", "true");
    expect(visible()).toEqual([
      "Hecho",
      "Más acciones",
      "Volver a por hacer",
      "Retirar el de esta semana",
      "Retirar el de la próxima",
      "Editar",
      "Descartar",
    ]);
  });

  it("closes with Escape from any of its buttons and returns the focus", async () => {
    const { user } = setup(oneTask(both));
    await openMore(user, both.title);
    within(card(both.title)).getByRole("button", { name: /Editar la tarea/ }).focus();
    await user.keyboard("{Escape}");
    expect(moreButton(both.title)).toHaveAttribute("aria-expanded", "false");
    expect(moreButton(both.title)).toHaveFocus();
    expect(within(card(both.title)).queryByRole("button", { name: /Editar la tarea/ })).not.toBeInTheDocument();
  });

  it("is not offered when the main action is the only one", () => {
    setup(board({ columns: { todo: [], in_progress: [], done_this_week: [DONE_TASK] } }));
    expect(within(card(DONE_TASK.title)).getAllByRole("button").map((b) => b.textContent)).toEqual(["Reabrir"]);
  });

  it("closes after a saved action and stays open, with the reason, after a refused one", async () => {
    const api = fakeApi({
      board: jest.fn().mockResolvedValue(oneTask(both)),
      withdraw: jest
        .fn()
        .mockRejectedValueOnce(new ApiError(409, "withdrawal_closed", "El compromiso ya no se puede retirar."))
        .mockResolvedValue({}),
    });
    const { user } = setup(oneTask(both), api);
    await openMore(user, both.title);
    const withdrawNext = () => within(card(both.title)).getByRole("button", { name: /Retirar el compromiso de la próxima/ });
    await user.click(withdrawNext());
    expect(await within(card(both.title)).findByRole("alert")).toHaveTextContent("El compromiso ya no se puede retirar.");
    await user.click(withdrawNext());
    expect(await screen.findByText("Compromiso retirado")).toBeInTheDocument();
    expect(api.withdraw).toHaveBeenLastCalledWith(CODE, both.id, NEXT_WEEK);
    expect(moreButton(both.title)).toHaveAttribute("aria-expanded", "false");
    expect(card(both.title)).toHaveFocus();
  });
});

describe("saved, but the board could not be reloaded", () => {
  const SAVED = "Se guardó, pero no se pudo actualizar el tablero.";
  const failing = () =>
    jest.fn().mockResolvedValue(board()).mockRejectedValueOnce(new ApiError(500, "boom", "El servidor falló."));

  it("creating: folds and clears the form, and «Actualizar» only reloads", async () => {
    const created = task({ id: "TSK-EJ-040", title: "Creada una vez (ejemplo)" });
    const api = fakeApi({
      create: jest.fn().mockResolvedValue(created),
      board: failing()
        .mockRejectedValueOnce(new ApiError(500, "boom", "El servidor falló."))
        .mockResolvedValue(board({ columns: { todo: [created], in_progress: [], done_this_week: [] } })),
    });
    const { user } = setup(board(), api);
    const form = await openNewTask(user);
    await user.type(within(form).getByLabelText("Título"), created.title);
    await user.click(within(form).getByRole("button", { name: "Crear tarea" }));
    const notice = (await screen.findByText(SAVED)).closest("[role=status]");
    expect(notice).toHaveFocus();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText("El servidor falló.")).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Nueva tarea" })).not.toBeInTheDocument();
    expect(within(await openNewTask(user)).getByLabelText("Título")).toHaveValue("");
    expect(column("Por hacer")).toBeInTheDocument();

    // A second failure keeps the notice; the next success removes it.
    await user.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() => expect(api.board).toHaveBeenCalledTimes(2));
    await user.click(await screen.findByRole("button", { name: "Actualizar" }));
    expect(await screen.findByRole("article", { name: `Tarea: ${created.title}` })).toBeInTheDocument();
    expect(screen.queryByText(SAVED)).not.toBeInTheDocument();
    expect(screen.getByText("Tablero actualizado")).toHaveFocus();
    expect(api.board).toHaveBeenCalledTimes(3);
    expect(api.create).toHaveBeenCalledTimes(1);
  });

  it("starting a task: no error on the card", async () => {
    const api = fakeApi({ board: failing() });
    const { user } = setup(board({ columns: { todo: [TODO_TASK], in_progress: [], done_this_week: [] } }), api);
    await user.click(within(card(TODO_TASK.title)).getByRole("button", { name: /Empezar la tarea/ }));
    expect(await screen.findByText(SAVED)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() => expect(screen.queryByText(SAVED)).not.toBeInTheDocument());
    expect(api.transition).toHaveBeenCalledTimes(1);
  });

  it("recording a cause: closes its form so it cannot be sent again", async () => {
    const item = pendingCause();
    const api = fakeApi({ board: failing() });
    const { user } = setup(board({ pending_causes: [item] }), api);
    const form = screen.getByRole("form", { name: `Registrar motivo de «${item.task_title}»` });
    await user.type(within(form).getByLabelText(/Motivo de incumplimiento/), "Faltaba un dato (ejemplo).");
    await user.click(within(form).getByRole("button", { name: "Registrar motivo" }));
    expect(await screen.findByText(SAVED)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: /Registrar motivo/ })).not.toBeInTheDocument();
    expect(screen.getByText("Motivo registrado.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() => expect(screen.queryByText(item.task_title)).not.toBeInTheDocument());
    expect(api.recordCause).toHaveBeenCalledTimes(1);
  });
});

describe("answers out of order", () => {
  const boardWith = (phase: number, title: string) =>
    board({
      phase,
      columns: { todo: [task({ id: `TSK-EJ-P${phase}`, phase, title })], in_progress: [], done_this_week: [] },
    });

  it("two phase changes in a row: only the last chosen phase is painted", async () => {
    const answers = { 1: deferred<TaskBoard>(), 2: deferred<TaskBoard>() };
    const api = fakeApi({ board: jest.fn((_code: string, phase: 1 | 2) => answers[phase].promise) });
    const { user } = setup(board(), api);
    await user.selectOptions(screen.getByLabelText("Fase"), "1");
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    await act(async () => answers[1].resolve(boardWith(1, "De la fase 1 (ejemplo)")));
    expect(screen.queryByText("De la fase 1 (ejemplo)")).not.toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Cargando las tareas…" })).toBeInTheDocument();
    await act(async () => answers[2].resolve(boardWith(2, "De la fase 2 (ejemplo)")));
    expect(screen.getByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
    expect(screen.getByLabelText("Fase")).toHaveValue("2");
  });

  it("a late failure of an abandoned phase does not hide the chosen one", async () => {
    const answers = { 1: deferred<TaskBoard>(), 2: deferred<TaskBoard>() };
    const api = fakeApi({ board: jest.fn((_code: string, phase: 1 | 2) => answers[phase].promise) });
    const { user } = setup(board(), api);
    await user.selectOptions(screen.getByLabelText("Fase"), "1");
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    await act(async () => answers[2].resolve(boardWith(2, "De la fase 2 (ejemplo)")));
    await act(async () => answers[1].reject(new ApiError(500, "boom", "El servidor falló.")));
    expect(screen.getByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a phase change during a write reloads the chosen phase and leaves the focus alone", async () => {
    const write = deferred<Task>();
    const api = fakeApi({
      transition: jest.fn(() => write.promise),
      board: jest.fn(async (_code: string, phase: number) => boardWith(phase, `De la fase ${phase} (ejemplo)`)),
    });
    const { user } = setup(boardWith(3, "De la fase 3 (ejemplo)"), api);
    await user.click(screen.getByRole("button", { name: /Empezar la tarea/ }));
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    expect(await screen.findByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
    screen.getByLabelText("Fase").focus();
    await act(async () => write.resolve(task()));
    expect(await screen.findByText("Tarea movida a En curso")).toBeInTheDocument();
    expect(api.board.mock.calls.map(([, phase]) => phase)).toEqual([2, 2]);
    expect(screen.getByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
    expect(screen.queryByText("De la fase 3 (ejemplo)")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Fase")).toHaveFocus();
  });

  it("a phase change during the reload of a write discards that reload", async () => {
    const reload = deferred<TaskBoard>();
    const api = fakeApi({
      board: jest.fn((_code: string, phase: number) =>
        phase === 3 ? reload.promise : Promise.resolve(boardWith(phase, "De la fase 2 (ejemplo)")),
      ),
    });
    const { user } = setup(boardWith(3, "De la fase 3 (ejemplo)"), api);
    await user.click(screen.getByRole("button", { name: /Empezar la tarea/ }));
    await waitFor(() => expect(api.board).toHaveBeenCalledWith(CODE, 3));
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    await act(async () => reload.resolve(boardWith(3, "De la fase 3 (ejemplo)")));
    expect(screen.getByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
    expect(screen.queryByText("De la fase 3 (ejemplo)")).not.toBeInTheDocument();
  });

  it("a write refused after leaving its phase is still told", async () => {
    const write = deferred<Task>();
    const api = fakeApi({
      transition: jest.fn(() => write.promise),
      board: jest.fn().mockResolvedValue(boardWith(2, "De la fase 2 (ejemplo)")),
    });
    const { user } = setup(boardWith(3, "De la fase 3 (ejemplo)"), api);
    await user.click(screen.getByRole("button", { name: /Empezar la tarea/ }));
    await user.selectOptions(screen.getByLabelText("Fase"), "2");
    await screen.findByText("De la fase 2 (ejemplo)");
    await act(async () => write.reject(new ApiError(409, "invalid_transition", "Esa transición no está permitida.")));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "No se pudo guardar el cambio en la fase 3 · Anteproyecto: Esa transición no está permitida.",
    );
    expect(screen.getByText("De la fase 2 (ejemplo)")).toBeInTheDocument();
  });
});

describe("phases, loading and errors", () => {
  it("keeps the phase selector, with its focus, while loading and after an error", async () => {
    const first = deferred<TaskBoard>();
    const api = fakeApi({
      board: jest.fn().mockReturnValueOnce(first.promise).mockResolvedValue(board({ phase: 1 })),
    });
    const { user } = setup(board(), api);
    const select = screen.getByLabelText("Fase");
    select.focus();
    await user.selectOptions(select, "2");
    expect(screen.getByRole("status", { name: "Cargando las tareas…" })).toBeInTheDocument();
    expect(select).toBeInTheDocument();
    expect(select).toHaveFocus();
    await act(async () => first.reject(new ApiError(500, "boom", "El servidor falló.")));
    expect(screen.getByRole("alert")).toHaveTextContent("El servidor falló.");
    expect(select).toHaveFocus();
    await user.selectOptions(select, "1");
    expect(await screen.findByRole("region", { name: "Por hacer" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers the phase selector when the initial board could not be loaded", () => {
    setup(null, fakeApi(), { initialError: "No se pudo cargar el tablero.", initialPhase: 3 });
    expect(screen.getByLabelText("Fase")).toHaveValue("3");
  });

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
    expect(await screen.findByText("Fase anterior: sus tareas son de solo lectura.")).toBeInTheDocument();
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
    const { user, container } = setup(rich);
    expect(await axe(container)).toHaveNoViolations();
    await openMore(user, TODO_TASK.title);
    await openMore(user, IN_PROGRESS_TASK.title);
    await user.click(
      within(card(IN_PROGRESS_TASK.title)).getByRole("button", { name: `Descartar la tarea «${IN_PROGRESS_TASK.title}»` }),
    );
    await openNewTask(user);
    await openWipLimit(user);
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
