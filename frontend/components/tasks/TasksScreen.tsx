"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import { ApiError } from "@/lib/api";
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
import { CONTROL } from "./fields";
import { NewTaskForm } from "./NewTaskForm";
import { PendingCauses } from "./PendingCauses";
import { TaskCard } from "./TaskCard";
import { WipLimitForm } from "./WipLimitForm";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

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
  const [board, setBoard] = useState<TaskBoard | null>(initialBoard);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(initialBoard ? null : initialError);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [focusRequest, setFocusRequest] = useState<{ taskId?: string; seq: number } | null>(null);
  const sequence = useRef(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);

  async function loadPhase(nextPhase: number) {
    setPhase(nextPhase);
    setBoard(null);
    setLoading(true);
    setLoadError(null);
    setStatusMessage(null);
    setFocusRequest(null);
    try {
      setBoard(await api.board(code, nextPhase));
    } catch (caught) {
      setLoadError(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
    } finally {
      setLoading(false);
    }
  }

  async function onWrite<T>(write: () => Promise<T>, message: string, focusTaskId?: string): Promise<void> {
    await write();
    // The server is the source of truth: every write reloads the board of the selected phase.
    const next = await api.board(code, phase);
    setBoard(next);
    setStatusMessage(message);
    sequence.current += 1;
    setFocusRequest({ taskId: focusTaskId, seq: sequence.current });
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
    // If the task left the board (discarded), the announcement takes the focus.
    (target ?? statusRef.current)?.focus();
  }, [focusRequest]);

  const showLoading = loading || (board === null && loadError === null);

  return (
    <div ref={rootRef} className="flex min-w-0 flex-col gap-4">
      {statusMessage ? (
        <Notice tone="ok" ref={statusRef} tabIndex={-1}>
          {statusMessage}
        </Notice>
      ) : null}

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
          <header className="flex min-w-0 flex-col gap-2">
            <h2 className="wrap-anywhere text-l font-semibold">{weekRangeLabel(board.week_start)}</h2>
            <p className="wrap-anywhere text-s text-muted">{commitmentSummary(board.commitment)}</p>
            <div className="flex min-w-0 flex-col gap-1 sm:max-w-xs">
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

          {board.phase < board.current_phase ? (
            <Notice tone="warn">
              Fase anterior: las tareas y los compromisos de esta fase son de solo lectura.
            </Notice>
          ) : null}
          {board.phase > board.current_phase ? (
            <Notice tone="info">Fase futura: todavía no hay tareas en esta fase.</Notice>
          ) : null}

          <div className="grid min-w-0 gap-4 md:grid-cols-3">
            <TaskColumn
              title="Por hacer"
              count={String(board.columns.todo.length)}
              empty="No hay tareas por hacer."
              tasks={board.columns.todo}
            >
              {board.columns.todo.map((task) => (
                <TaskCard
                  key={task.id}
                  code={code}
                  task={task}
                  members={members}
                  weekStart={board.week_start}
                  api={api}
                  onWrite={onWrite}
                />
              ))}
            </TaskColumn>
            <TaskColumn
              title="En curso"
              count={`${board.columns.in_progress.length} / ${board.wip_limit}`}
              empty="No hay tareas en curso."
              overLimit={board.over_limit}
              tasks={board.columns.in_progress}
            >
              {board.columns.in_progress.map((task) => (
                <TaskCard
                  key={task.id}
                  code={code}
                  task={task}
                  members={members}
                  weekStart={board.week_start}
                  api={api}
                  onWrite={onWrite}
                />
              ))}
            </TaskColumn>
            <TaskColumn
              title="Hecho esta semana"
              count={String(board.columns.done_this_week.length)}
              empty="No hay tareas hechas esta semana."
              tasks={board.columns.done_this_week}
            >
              {board.columns.done_this_week.map((task) => (
                <TaskCard
                  key={task.id}
                  code={code}
                  task={task}
                  members={members}
                  weekStart={board.week_start}
                  api={api}
                  onWrite={onWrite}
                />
              ))}
            </TaskColumn>
          </div>

          {board.permissions.can_edit ? (
            <Panel title="Nueva tarea">
              <NewTaskForm code={code} members={members} api={api} onWrite={onWrite} />
            </Panel>
          ) : null}

          <Panel title="Compromisos no cumplidos" titleId="pending-causes-title">
            <PendingCauses code={code} causes={board.pending_causes} api={api} onWrite={onWrite} />
          </Panel>

          <Panel title="Límite de trabajo en curso">
            {board.permissions.can_edit_wip_limit ? (
              <WipLimitForm code={code} wipLimit={board.wip_limit} api={api} onWrite={onWrite} />
            ) : (
              <p className="text-m">Límite de trabajo en curso: {board.wip_limit}</p>
            )}
          </Panel>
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
  tasks,
  children,
}: {
  title: string;
  count: string;
  empty: string;
  overLimit?: boolean;
  tasks: readonly Task[];
  children: ReactNode;
}) {
  return (
    <section
      aria-label={title}
      className="flex min-w-0 flex-col gap-2 rounded-base border border-hair bg-surface-2/50 p-3"
    >
      <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-m font-semibold">{title}</h3>
        <span className="text-s text-muted">{count}</span>
      </div>
      {overLimit ? (
        <p className="wrap-anywhere rounded-base bg-warn-soft px-2 py-1 text-s text-warn">
          Por encima del límite de trabajo en curso
        </p>
      ) : null}
      {tasks.length === 0 ? <p className="text-s text-muted">{empty}</p> : children}
    </section>
  );
}
