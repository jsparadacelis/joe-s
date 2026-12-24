"use client";

import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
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
  type TaskTransitionInput,
  type TasksApi,
  validateDiscardReason,
  validateTaskTitle,
} from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, isRepeatClick, placeError, type PlacedError } from "./fields";

export type WriteAndReload = <T>(write: () => Promise<T>, message: string, focusTaskId?: string) => Promise<void>;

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

const ACTIVE_FOR_TRANSITION: readonly TaskAction[] = ["start", "finish", "return", "reopen"];

export function TaskCard({ code, task, members, weekStart, api, onWrite }: TaskCardProps) {
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [discardOpen, setDiscardOpen] = useState(false);
  const [discardDraft, setDiscardDraft] = useState("");
  const [discardError, setDiscardError] = useState<string | undefined>(undefined);
  const [discardFormError, setDiscardFormError] = useState<string | null>(null);
  const [discardBusy, setDiscardBusy] = useState(false);
  const discardBusyRef = useRef(false);
  const discardButtonRef = useRef<HTMLButtonElement>(null);
  const discardInputRef = useRef<HTMLTextAreaElement>(null);

  const [editOpen, setEditOpen] = useState(false);
  const [editTitle, setEditTitle] = useState(task.title);
  const [editAssignee, setEditAssignee] = useState(task.assignee_id ?? "");
  const [editError, setEditError] = useState<PlacedError | null>(null);
  const [editFormError, setEditFormError] = useState<string | null>(null);
  const [editBusy, setEditBusy] = useState(false);
  const editBusyRef = useRef(false);
  const editButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (discardOpen) discardInputRef.current?.focus();
  }, [discardOpen]);

  async function runTransition(event: MouseEvent<HTMLButtonElement>, action: TaskAction) {
    if (isRepeatClick(event) || busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setActionError(null);
    const transition: TaskTransitionInput = { action };
    try {
      await onWrite(() => api.transition(code, task.id, transition), TRANSITION_MESSAGES[action], task.id);
    } catch (caught) {
      setActionError(placeError(caught, []).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  async function commitWeek(event: MouseEvent<HTMLButtonElement>, week: string) {
    if (isRepeatClick(event) || busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setActionError(null);
    try {
      await onWrite(() => api.commit(code, task.id, week), "Tarea comprometida", task.id);
    } catch (caught) {
      setActionError(placeError(caught, []).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  async function withdrawWeek(event: MouseEvent<HTMLButtonElement>, week: string) {
    if (isRepeatClick(event) || busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setActionError(null);
    try {
      await onWrite(() => api.withdraw(code, task.id, week), "Compromiso retirado", task.id);
    } catch (caught) {
      setActionError(placeError(caught, []).message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  function openDiscard(event: MouseEvent<HTMLButtonElement>) {
    if (isRepeatClick(event) || busyRef.current) return;
    setActionError(null);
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
    discardButtonRef.current?.focus();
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
    editButtonRef.current?.focus();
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

      <div className="flex min-w-0 flex-wrap gap-2">
        {task.permissions.actions.map((action) =>
          action === "discard" ? (
            <Button
              key={action}
              ref={discardButtonRef}
              size="sm"
              aria-label={actionAriaLabel(action, task.title)}
              disabled={busy}
              onClick={openDiscard}
            >
              {ACTION_LABELS[action]}
            </Button>
          ) : ACTIVE_FOR_TRANSITION.includes(action) ? (
            <Button
              key={action}
              size="sm"
              variant={action === "start" || action === "finish" ? "primary" : "default"}
              aria-label={actionAriaLabel(action, task.title)}
              disabled={busy}
              onClick={(event) => void runTransition(event, action)}
            >
              {ACTION_LABELS[action]}
            </Button>
          ) : null,
        )}
        {task.permissions.can_edit ? (
          <Button
            ref={editButtonRef}
            size="sm"
            aria-label={`Editar la tarea «${task.title}»`}
            disabled={busy}
            onClick={openEdit}
          >
            Editar
          </Button>
        ) : null}
      </div>

      {task.permissions.can_commit_weeks.length > 0 ? (
        <div className="flex min-w-0 flex-wrap gap-2">
          {task.permissions.can_commit_weeks.map((week) => {
            const current = week === weekStart;
            return (
              <Button
                key={`commit-${week}`}
                size="sm"
                aria-label={
                  current
                    ? `Comprometer para esta semana la tarea «${task.title}»`
                    : `Comprometer para la próxima semana la tarea «${task.title}»`
                }
                disabled={busy}
                onClick={(event) => void commitWeek(event, week)}
              >
                {current ? "Comprometer esta semana" : "Comprometer la próxima semana"}
              </Button>
            );
          })}
        </div>
      ) : null}

      {task.commitments.some((commitment) => commitment.permissions.can_withdraw) ? (
        <div className="flex min-w-0 flex-wrap gap-2">
          {task.commitments
            .filter((commitment) => commitment.permissions.can_withdraw)
            .map((commitment) => {
              const current = commitment.week_start === weekStart;
              const next = commitment.week_start === addDaysIso(weekStart, 7);
              const when = current ? "esta semana" : next ? "la próxima semana" : "esa semana";
              return (
                <Button
                  key={`withdraw-${commitment.week_start}`}
                  size="sm"
                  aria-label={`Retirar el compromiso de ${when} de la tarea «${task.title}»`}
                  disabled={busy}
                  onClick={(event) => void withdrawWeek(event, commitment.week_start)}
                >
                  Retirar compromiso
                </Button>
              );
            })}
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
