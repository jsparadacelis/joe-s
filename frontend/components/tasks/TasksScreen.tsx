"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import type { Member } from "@/lib/members";
import { PHASES } from "@/lib/phases";
import {
  commitmentSummary,
  phaseLabel,
  tasksApiFor,
  weekRangeLabel,
  type Task,
  type TaskBoard,
  type TasksApi,
} from "@/lib/tasks";
import { CONTROL, isRepeatClick, placeError } from "./fields";
import { NewTaskForm } from "./NewTaskForm";
import { PendingCauses } from "./PendingCauses";
import { TaskCard, type WriteAndReload } from "./TaskCard";
import { WipLimitForm } from "./WipLimitForm";

export type TasksScreenProps = {
  code: string;
  /** `null` with `initialError` shows the error and retry; `null` without it shows loading. */
  initialBoard: TaskBoard | null;
  members: Member[];
  initialPhase?: number;
  initialError?: string | null;
  api?: TasksApi;
};

/** «Tareas y semana» tab of a project (RGB-40): board by phase, commitments and miss causes. */
export function TasksScreen({
  code,
  initialBoard,
  members,
  initialPhase,
  initialError = null,
  api: given,
}: TasksScreenProps) {
  // One API per screen: the simulated PRY-EJ implementation keeps its state while the screen lives.
  const [fallbackApi] = useState(() => given ?? tasksApiFor(code));
  const api = given ?? fallbackApi;

  const [phase, setPhase] = useState<number>(() => initialPhase ?? initialBoard?.phase ?? 0);
  // The chosen phase as the pending requests see it: a new object per choice, so they can tell it changed.
  const chosen = useRef({ phase });
  // Number of the last board request: any other answer is stale and is not painted.
  const lastRequest = useRef(0);
  const [board, setBoard] = useState<TaskBoard | null>(initialBoard);
  const [weekStart, setWeekStart] = useState<string | null>(initialBoard?.week_start ?? null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(initialBoard ? null : initialError);
  /** A write was saved but the board on screen does not show it yet. */
  const [outdated, setOutdated] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  /** A write refused after leaving its phase: its form is gone, so the screen tells it. */
  const [lostWriteError, setLostWriteError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [newTaskOpen, setNewTaskOpen] = useState(false);
  const [focusRequest, setFocusRequest] = useState<{ taskId?: string; seq: number } | null>(null);
  const sequence = useRef(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const outdatedRef = useRef<HTMLDivElement>(null);

  /**
   * Asks for the board of the chosen phase. `superseded` means a newer request took over: the caller
   * must leave the screen alone. It never rejects.
   */
  async function requestBoard(): Promise<{ result: "painted" | "superseded" } | { result: "failed"; message: string }> {
    const request = ++lastRequest.current;
    try {
      const next = await api.board(code, chosen.current.phase);
      if (request !== lastRequest.current) return { result: "superseded" };
      setBoard(next);
      setWeekStart(next.week_start);
      setLoadError(null);
      setOutdated(false);
    } catch (caught) {
      if (request !== lastRequest.current) return { result: "superseded" };
      setLoading(false);
      setRefreshing(false);
      return { result: "failed", message: placeError(caught, []).message };
    }
    setLoading(false);
    setRefreshing(false);
    return { result: "painted" };
  }

  function requestFocus(taskId?: string) {
    sequence.current += 1;
    setFocusRequest({ taskId, seq: sequence.current });
  }

  async function loadPhase(nextPhase: number) {
    chosen.current = { phase: nextPhase };
    setPhase(nextPhase);
    setBoard(null);
    setLoading(true);
    setLoadError(null);
    setOutdated(false);
    setLostWriteError(null);
    setStatusMessage(null);
    setNewTaskOpen(false);
    setFocusRequest(null);
    const answer = await requestBoard();
    if (answer.result === "failed") setLoadError(answer.message);
  }

  /** Rejects only when the write itself fails: a saved change is never presented as an error. */
  const onWrite: WriteAndReload = async (write, message, focusTaskId) => {
    const startedOn = chosen.current;
    let result: Awaited<ReturnType<typeof write>>;
    try {
      result = await write();
    } catch (caught) {
      if (chosen.current !== startedOn) {
        setLostWriteError(
          `No se pudo guardar el cambio en la fase ${phaseLabel(startedOn.phase)}: ${placeError(caught, []).message}`,
        );
      }
      throw caught;
    }
    setLostWriteError(null);
    // The server is the source of truth: every write reloads the board of the chosen phase.
    const answer = await requestBoard();
    if (answer.result === "superseded") return;
    setStatusMessage(answer.result === "painted" ? message : null);
    if (answer.result === "failed") setOutdated(true);
    // Whoever moved to another phase meanwhile keeps the focus where it is.
    if (chosen.current !== startedOn) return;
    requestFocus(typeof focusTaskId === "function" ? focusTaskId(result) : focusTaskId);
  };

  async function refresh() {
    setRefreshing(true);
    const answer = await requestBoard();
    if (answer.result !== "painted") return;
    setStatusMessage("Tablero actualizado");
    requestFocus();
  }

  useEffect(() => {
    if (!focusRequest) return;
    const root = rootRef.current;
    if (!root) return;
    let target: HTMLElement | null = null;
    if (focusRequest.taskId) {
      const cards = Array.from(root.querySelectorAll<HTMLElement>("[data-task-id]"));
      target = cards.find((item) => item.dataset.taskId === focusRequest.taskId) ?? null;
    }
    // A saved change that is not on screen yet, or a task that left the board: the announcement takes the focus.
    (outdatedRef.current ?? target ?? statusRef.current)?.focus();
  }, [focusRequest]);

  const showLoading = loading || (board === null && loadError === null && !outdated);
  const cards = (tasks: readonly Task[], week: string) =>
    tasks.map((task) => (
      <TaskCard key={task.id} code={code} task={task} members={members} weekStart={week} api={api} onWrite={onWrite} />
    ));

  return (
    <div ref={rootRef} className="flex min-w-0 flex-col gap-4">
      {statusMessage ? (
        <Notice tone="ok" ref={statusRef} tabIndex={-1}>
          {statusMessage}
        </Notice>
      ) : null}
      {outdated ? (
        <Notice tone="warn" ref={outdatedRef} tabIndex={-1}>
          <p className="wrap-anywhere">Se guardó, pero no se pudo actualizar el tablero.</p>
          <div className="mt-2 flex min-w-0 flex-wrap gap-2">
            <Button size="sm" aria-disabled={refreshing || undefined} onClick={() => (refreshing ? undefined : void refresh())}>
              {refreshing ? "Actualizando…" : "Actualizar"}
            </Button>
          </div>
        </Notice>
      ) : null}
      {lostWriteError ? (
        <Notice tone="bad">
          <p className="wrap-anywhere">{lostWriteError}</p>
        </Notice>
      ) : null}

      <header className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 flex-col gap-2">
          {weekStart ? <h2 className="wrap-anywhere text-l font-semibold">{weekRangeLabel(weekStart)}</h2> : null}
          {board ? <p className="wrap-anywhere text-s text-muted">{commitmentSummary(board.commitment)}</p> : null}
        </div>
        <div className="flex min-w-0 flex-col gap-1 sm:w-64 sm:flex-none">
          <label htmlFor="tasks-phase" className="text-s font-medium">
            Fase
          </label>
          <select
            id="tasks-phase"
            value={phase}
            className={`${CONTROL} border-hair`}
            onChange={(event) => void loadPhase(Number(event.target.value))}
          >
            {PHASES.map((item) => (
              <option key={item.id} value={item.id}>
                {phaseLabel(item.id)}
              </option>
            ))}
          </select>
        </div>
      </header>

      {showLoading ? (
        <div
          role="status"
          aria-label="Cargando las tareas…"
          className="rounded-base border border-hair bg-surface-2 px-3 py-2.5 text-s text-muted"
        >
          Cargando las tareas…
        </div>
      ) : null}

      {!showLoading && board === null && loadError !== null ? (
        <Notice tone="bad">
          <p className="wrap-anywhere">{loadError}</p>
          <div className="mt-2 flex min-w-0 flex-wrap gap-2">
            <Button size="sm" onClick={() => void loadPhase(phase)}>
              Reintentar
            </Button>
          </div>
        </Notice>
      ) : null}

      {!showLoading && board !== null ? (
        <>
          {board.phase < board.current_phase ? (
            <Notice tone="warn">Fase anterior: sus tareas son de solo lectura.</Notice>
          ) : null}
          {board.phase > board.current_phase ? (
            <Notice tone="info">Fase futura: todavía no hay tareas en esta fase.</Notice>
          ) : null}

          {board.pending_causes.length > 0 ? (
            <Panel title="Compromisos no cumplidos" titleId="pending-causes-title">
              <PendingCauses code={code} causes={board.pending_causes} api={api} onWrite={onWrite} />
            </Panel>
          ) : null}

          {board.permissions.can_edit ? (
            <div className="flex min-w-0 flex-col items-start gap-3">
              <Button
                size="sm"
                variant="primary"
                aria-expanded={newTaskOpen}
                aria-controls="new-task-panel"
                onClick={(event) => {
                  if (!isRepeatClick(event)) setNewTaskOpen(!newTaskOpen);
                }}
              >
                Nueva tarea
              </Button>
              {/* Hidden, not removed: folding it keeps the draft. */}
              <div id="new-task-panel" hidden={!newTaskOpen} className="w-full min-w-0">
                <Panel>
                  <NewTaskForm
                    code={code}
                    members={members}
                    api={api}
                    open={newTaskOpen}
                    onWrite={onWrite}
                    onSaved={() => setNewTaskOpen(false)}
                  />
                </Panel>
              </div>
            </div>
          ) : null}

          <div className="grid min-w-0 gap-4 md:grid-cols-3">
            <TaskColumn title="Por hacer" count={String(board.columns.todo.length)} empty="No hay tareas por hacer.">
              {cards(board.columns.todo, board.week_start)}
            </TaskColumn>
            <TaskColumn
              title="En curso"
              count={`${board.columns.in_progress.length} / ${board.wip_limit}`}
              empty="No hay tareas en curso."
              overLimit={board.over_limit}
              settings={
                board.permissions.can_edit_wip_limit ? (
                  <WipLimitForm code={code} wipLimit={board.wip_limit} api={api} onWrite={onWrite} />
                ) : null
              }
            >
              {cards(board.columns.in_progress, board.week_start)}
            </TaskColumn>
            <TaskColumn
              title="Hecho esta semana"
              count={String(board.columns.done_this_week.length)}
              empty="No hay tareas hechas esta semana."
            >
              {cards(board.columns.done_this_week, board.week_start)}
            </TaskColumn>
          </div>
        </>
      ) : null}
    </div>
  );
}

function TaskColumn({
  title,
  count,
  empty,
  overLimit = false,
  settings = null,
  children,
}: {
  title: string;
  count: string;
  empty: string;
  overLimit?: boolean;
  settings?: ReactNode;
  children: ReactNode[];
}) {
  return (
    <section
      aria-label={title}
      className="flex min-w-0 flex-col gap-2 rounded-base border border-hair bg-surface-2/50 p-3"
    >
      <div className="flex min-h-8 min-w-0 flex-wrap items-center gap-2">
        <h3 className="mr-auto text-m font-semibold">{title}</h3>
        <span className="text-s text-muted">{count}</span>
        {settings}
      </div>
      {overLimit ? (
        <p className="wrap-anywhere rounded-base bg-warn-soft px-2 py-1 text-s text-warn">
          Por encima del límite de trabajo en curso
        </p>
      ) : null}
      {children.length === 0 ? <p className="text-s text-muted">{empty}</p> : children}
    </section>
  );
}
