"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type MouseEvent } from "react";
import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { StatusChip } from "@/components/ui/StatusChip";
import type { Member } from "@/lib/members";
import {
  ACTION_LABELS,
  actionAriaLabel,
  addDaysIso,
  assigneeLabel,
  commitmentLabel,
  type Task,
  type TaskAction,
  type TaskChanges,
  type TasksApi,
  validateDiscardReason,
  validateTaskTitle,
} from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, isRepeatClick, placeError, type PlacedError } from "./fields";

/**
 * Runs a write and reloads the board. It rejects only when the write itself fails; if the change was saved
 * but the reload failed it resolves, and the screen tells it.
 */
export type WriteAndReload = <T>(
  write: () => Promise<T>,
  message: string,
  focusTaskId?: string | ((result: T) => string),
) => Promise<void>;

export type TaskCardProps = {
  code: string;
  task: Task;
  members: Member[];
  weekStart: string;
  api: TasksApi;
  onWrite: WriteAndReload;
};

const TRANSITION_MESSAGES: Record<TaskAction, string> = {
  start: "Tarea movida a En curso",
  finish: "Tarea marcada como hecha",
  return: "Tarea devuelta a Por hacer",
  reopen: "Tarea reabierta",
  discard: "Tarea descartada",
};

/** The action that stays on sight; every other one goes behind «Más acciones». */
const MAIN_ACTIONS: readonly TaskAction[] = ["start", "finish", "reopen"];

export function TaskCard({ code, task, members, weekStart, api, onWrite }: TaskCardProps) {
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [moreOpen, setMoreOpen] = useState(false);
  const moreButtonRef = useRef<HTMLButtonElement>(null);

  const [discardOpen, setDiscardOpen] = useState(false);
  const [discardDraft, setDiscardDraft] = useState("");
  const [discardError, setDiscardError] = useState<string | undefined>(undefined);
  const [discardFormError, setDiscardFormError] = useState<string | null>(null);
  const [discardBusy, setDiscardBusy] = useState(false);
  const discardBusyRef = useRef(false);
  const discardInputRef = useRef<HTMLTextAreaElement>(null);

  const [editOpen, setEditOpen] = useState(false);
  const [editTitle, setEditTitle] = useState(task.title);
  const [editAssignee, setEditAssignee] = useState(task.assignee_id ?? "");
  const [editError, setEditError] = useState<PlacedError | null>(null);
  const [editFormError, setEditFormError] = useState<string | null>(null);
  const [editBusy, setEditBusy] = useState(false);
  const editBusyRef = useRef(false);

  useEffect(() => {
    if (discardOpen) discardInputRef.current?.focus();
  }, [discardOpen]);

  async function run<T>(event: MouseEvent<HTMLButtonElement>, write: () => Promise<T>, message: string) {
    if (isRepeatClick(event) || busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setActionError(null);
    try {
      await onWrite(write, message, task.id);
      setMoreOpen(false);
    } catch (caught) {
      setActionError(placeError(caught, []).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  const runTransition = (event: MouseEvent<HTMLButtonElement>, action: TaskAction) =>
    void run(event, () => api.transition(code, task.id, { action }), TRANSITION_MESSAGES[action]);

  function closeMoreOnEscape(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Escape" || !moreOpen) return;
    event.stopPropagation();
    setMoreOpen(false);
    moreButtonRef.current?.focus();
  }

  function openDiscard(event: MouseEvent<HTMLButtonElement>) {
    if (isRepeatClick(event) || busyRef.current) return;
    setActionError(null);
    setMoreOpen(false);
    setEditOpen(false);
    setDiscardDraft("");
    setDiscardError(undefined);
    setDiscardFormError(null);
    setDiscardOpen(true);
  }

  function cancelDiscard() {
    setDiscardOpen(false);
    setDiscardError(undefined);
    setDiscardFormError(null);
    moreButtonRef.current?.focus();
  }

  async function submitDiscard(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (discardBusyRef.current) return;
    const problem = validateDiscardReason(discardDraft);
    if (problem) {
      setDiscardError(problem);
      return;
    }
    discardBusyRef.current = true;
    setDiscardBusy(true);
    setDiscardError(undefined);
    setDiscardFormError(null);
    try {
      await onWrite(
        () => api.transition(code, task.id, { action: "discard", reason: discardDraft.trim() }),
        TRANSITION_MESSAGES.discard,
        task.id,
      );
      setDiscardOpen(false);
      setDiscardDraft("");
    } catch (caught) {
      const placed = placeError(caught, ["reason"]);
      if (placed.field === "reason") setDiscardError(placed.message);
      else setDiscardFormError(placed.message);
    } finally {
      discardBusyRef.current = false;
      setDiscardBusy(false);
    }
  }

  function openEdit(event: MouseEvent<HTMLButtonElement>) {
    if (isRepeatClick(event) || busyRef.current) return;
    setActionError(null);
    setMoreOpen(false);
    setDiscardOpen(false);
    setEditTitle(task.title);
    setEditAssignee(task.assignee_id ?? "");
    setEditError(null);
    setEditFormError(null);
    setEditOpen(true);
  }

  function cancelEdit() {
    setEditOpen(false);
    setEditError(null);
    setEditFormError(null);
    moreButtonRef.current?.focus();
  }

  async function submitEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (editBusyRef.current) return;
    const problem = validateTaskTitle(editTitle);
    if (problem) {
      setEditError({ field: "title", message: problem });
      return;
    }
    const changes: TaskChanges = {};
    const title = editTitle.trim();
    if (title !== task.title) changes.title = title;
    const assignee = editAssignee === "" ? null : editAssignee;
    if (assignee !== (task.assignee_id ?? null)) changes.assignee_id = assignee;
    if (Object.keys(changes).length === 0) {
      setEditFormError("No hay cambios que guardar.");
      return;
    }
    editBusyRef.current = true;
    setEditBusy(true);
    setEditError(null);
    setEditFormError(null);
    try {
      await onWrite(() => api.edit(code, task.id, changes), "Tarea actualizada", task.id);
      setEditOpen(false);
    } catch (caught) {
      const placed = placeError(caught, ["title", "assignee_id"]);
      if (placed.field === "title" || placed.field === "assignee_id") {
        setEditError({ field: placed.field, message: placed.message });
      } else {
        setEditFormError(placed.message);
      }
    } finally {
      editBusyRef.current = false;
      setEditBusy(false);
    }
  }

  const choosable = members.filter((m) => m.status !== "revoked");
  const extraAssignee =
    editAssignee !== "" && !choosable.some((m) => m.id === editAssignee) ? editAssignee : null;

  const { actions, can_commit_weeks: commitWeeks, can_edit: canEdit } = task.permissions;
  const mainAction = actions.find((action) => MAIN_ACTIONS.includes(action));
  const withdrawable = task.commitments.filter((commitment) => commitment.permissions.can_withdraw);
  const hasMore =
    canEdit || commitWeeks.length > 0 || withdrawable.length > 0 || actions.some((action) => action !== mainAction);

  return (
    <article
      id={`task-${task.id}`}
      data-task-id={task.id}
      aria-label={`Tarea: ${task.title}`}
      tabIndex={-1}
      className="flex min-w-0 flex-col gap-2 rounded-base border border-hair bg-surface p-3 focus-visible:ring-2 focus-visible:ring-point"
    >
      <div className="flex min-w-0 flex-col gap-1">
        <h4 className="wrap-anywhere text-m font-semibold">{task.title}</h4>
        <p className="wrap-anywhere text-s text-muted">{assigneeLabel(task.assignee_id, members)}</p>
        {task.commitments.length > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {task.commitments.map((commitment) => (
              <StatusChip key={commitment.week_start} tone="point">
                {commitmentLabel(commitment.week_start, weekStart)}
              </StatusChip>
            ))}
          </div>
        ) : null}
      </div>

      {actionError ? <Notice tone="bad">{actionError}</Notice> : null}

      {mainAction || hasMore ? (
        <div className="flex min-w-0 flex-col gap-2" onKeyDown={closeMoreOnEscape}>
          <div className="flex min-w-0 flex-wrap gap-2">
            {mainAction ? (
              <Button
                size="sm"
                variant={mainAction === "reopen" ? "default" : "primary"}
                aria-label={actionAriaLabel(mainAction, task.title)}
                disabled={busy}
                onClick={(event) => runTransition(event, mainAction)}
              >
                {ACTION_LABELS[mainAction]}
              </Button>
            ) : null}
            {hasMore ? (
              <Button
                ref={moreButtonRef}
                size="sm"
                aria-label={`Más acciones de la tarea «${task.title}»`}
                aria-expanded={moreOpen}
                aria-controls={`more-${task.id}`}
                onClick={(event) => {
                  if (!isRepeatClick(event)) setMoreOpen(!moreOpen);
                }}
              >
                Más acciones
                <ChevronDown aria-hidden="true" size={14} className={moreOpen ? "rotate-180" : ""} />
              </Button>
            ) : null}
          </div>

          {hasMore ? (
            <div id={`more-${task.id}`} hidden={!moreOpen}>
              <div className="flex min-w-0 flex-col gap-1.5 rounded-base bg-surface-2 p-2">
                {actions.includes("return") ? (
                  <Button
                    size="sm"
                    aria-label={actionAriaLabel("return", task.title)}
                    disabled={busy}
                    onClick={(event) => runTransition(event, "return")}
                  >
                    {ACTION_LABELS.return}
                  </Button>
                ) : null}
                {commitWeeks.map((week) => {
                  const current = week === weekStart;
                  return (
                    <Button
                      key={`commit-${week}`}
                      size="sm"
                      aria-label={`Comprometer para ${current ? "esta semana" : "la próxima semana"} la tarea «${task.title}»`}
                      disabled={busy}
                      onClick={(event) => void run(event, () => api.commit(code, task.id, week), "Tarea comprometida")}
                    >
                      {current ? "Comprometer esta semana" : "Comprometer la próxima semana"}
                    </Button>
                  );
                })}
                {withdrawable.map(({ week_start: week }) => {
                  const current = week === weekStart;
                  const next = week === addDaysIso(weekStart, 7);
                  const when = current ? "esta semana" : next ? "la próxima semana" : "esa semana";
                  const short = current ? "esta semana" : next ? "la próxima" : "esa semana";
                  return (
                    <Button
                      key={`withdraw-${week}`}
                      size="sm"
                      aria-label={`Retirar el compromiso de ${when} de la tarea «${task.title}»`}
                      disabled={busy}
                      onClick={(event) => void run(event, () => api.withdraw(code, task.id, week), "Compromiso retirado")}
                    >
                      {withdrawable.length > 1 ? `Retirar el de ${short}` : "Retirar compromiso"}
                    </Button>
                  );
                })}
                {canEdit ? (
                  <Button size="sm" aria-label={`Editar la tarea «${task.title}»`} disabled={busy} onClick={openEdit}>
                    Editar
                  </Button>
                ) : null}
                {actions.includes("discard") ? (
                  <Button
                    size="sm"
                    aria-label={actionAriaLabel("discard", task.title)}
                    disabled={busy}
                    onClick={openDiscard}
                  >
                    {ACTION_LABELS.discard}
                  </Button>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {discardOpen ? (
        <form
          aria-label={`Descartar tarea «${task.title}»`}
          onSubmit={submitDiscard}
          noValidate
          className="flex min-w-0 flex-col gap-2 border-t border-hair pt-2"
        >
          <Field
            id={`discard-${task.id}`}
            label="Motivo del descarte"
            hint="Obligatorio, máximo 1000 caracteres."
            error={discardError}
          >
            {(control) => (
              <textarea
                {...control}
                ref={discardInputRef}
                rows={2}
                value={discardDraft}
                onChange={(event) => {
                  setDiscardDraft(event.target.value);
                  if (discardError) setDiscardError(undefined);
                }}
              />
            )}
          </Field>
          {discardFormError ? <Notice tone="bad">{discardFormError}</Notice> : null}
          <div className="flex min-w-0 flex-wrap gap-2">
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={discardBusy}
              onClick={ignoreRepeatSubmit}
            >
              Confirmar descarte
            </Button>
            <Button type="button" size="sm" onClick={cancelDiscard}>
              Cancelar
            </Button>
          </div>
        </form>
      ) : null}

      {editOpen ? (
        <form
          aria-label={`Editar tarea «${task.title}»`}
          onSubmit={submitEdit}
          noValidate
          className="flex min-w-0 flex-col gap-2 border-t border-hair pt-2"
        >
          <Field
            id={`edit-title-${task.id}`}
            label="Título"
            error={editError?.field === "title" ? editError.message : undefined}
          >
            {(control) => (
              <input
                {...control}
                type="text"
                autoComplete="off"
                value={editTitle}
                onChange={(event) => {
                  setEditTitle(event.target.value);
                  if (editError?.field === "title") setEditError(null);
                }}
              />
            )}
          </Field>
          <Field
            id={`edit-assignee-${task.id}`}
            label="Responsable"
            error={editError?.field === "assignee_id" ? editError.message : undefined}
          >
            {(control) => (
              <select
                {...control}
                value={editAssignee}
                onChange={(event) => {
                  setEditAssignee(event.target.value);
                  if (editError?.field === "assignee_id") setEditError(null);
                }}
              >
                <option value="">Sin responsable</option>
                {choosable.map((member) => (
                  <option key={member.id} value={member.id}>
                    {member.email}
                  </option>
                ))}
                {extraAssignee ? <option value={extraAssignee}>{assigneeLabel(extraAssignee, members)}</option> : null}
              </select>
            )}
          </Field>
          {editFormError ? <Notice tone="bad">{editFormError}</Notice> : null}
          <div className="flex min-w-0 flex-wrap gap-2">
            <Button type="submit" size="sm" variant="primary" disabled={editBusy} onClick={ignoreRepeatSubmit}>
              Guardar cambios
            </Button>
            <Button type="button" size="sm" onClick={cancelEdit}>
              Cancelar
            </Button>
          </div>
        </form>
      ) : null}
    </article>
  );
}
