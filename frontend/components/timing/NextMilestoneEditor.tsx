"use client";

import { useEffect, useId, useRef, useState, useSyncExternalStore, type ChangeEvent, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import { ApiError } from "@/lib/api";
import {
  MILESTONE_FIELDS,
  MILESTONE_FIELD_FROM_API,
  MILESTONE_FIELD_LABELS,
  MILESTONE_NAME_MAX,
  milestoneDaysOverdue,
  milestoneOverdueText,
  saveNextMilestone,
  todayIsoDate,
  validateNextMilestone,
  type MilestoneDraft,
  type MilestoneErrors,
  type MilestoneField,
  type NextMilestone,
} from "@/lib/next-milestone";
import { formatDate } from "@/lib/timing";

export interface NextMilestoneEditorProps {
  code: string;
  initial: NextMilestone;
  /** ISO date (yyyy-mm-dd) to judge overdue against; defaults to the browser's local date. */
  today?: string;
  /** Saves the milestone; replaceable in tests. */
  saveAction?: (draft: { name: string; dueOn: string }) => Promise<NextMilestone>;
}

type FocusTarget = "opener" | "alert" | MilestoneField;

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const NO_PERMISSION = "Solo un socio, un director o el director de proyecto puede editar el próximo hito.";
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";

// The browser's date is only read on the client: the server (UTC) renders no overdue text, so its markup
// never disagrees with the browser's around midnight (no hydration mismatch).
const noSubscription = () => () => {};
const serverToday = () => null;

/** RGB-11 (B): the project's next milestone (name and date), edited by whoever steers the project. */
export function NextMilestoneEditor({ code, initial, today, saveAction }: NextMilestoneEditorProps) {
  const idPrefix = useId();
  const [milestone, setMilestone] = useState(initial);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<MilestoneDraft>({ name: "", dueOn: "" });
  const [errors, setErrors] = useState<MilestoneErrors>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);

  const submitting = useRef(false);
  const pending = useRef<FocusTarget | null>(null);
  const openerRef = useRef<HTMLButtonElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const dateRef = useRef<HTMLInputElement>(null);

  // Focus moves after the render that creates the target, once per request.
  useEffect(() => {
    const target = pending.current;
    if (!target) return;
    pending.current = null;
    ({ opener: openerRef, alert: alertRef, name: nameRef, dueOn: dateRef })[target].current?.focus();
  });

  const save = saveAction ?? ((value) => saveNextMilestone(code, value));
  const browserToday = useSyncExternalStore(noSubscription, todayIsoDate, serverToday);
  const referenceDay = today ?? browserToday;
  const daysOverdue = referenceDay ? milestoneDaysOverdue(milestone.dueOn, referenceDay) : 0;
  const reasonId = `${idPrefix}-reason`;

  function open() {
    setDone(false);
    setDraft({ name: milestone.name ?? "", dueOn: milestone.dueOn ?? "" });
    setErrors({});
    setActionError(null);
    setEditing(true);
    pending.current = "name";
  }

  function close() {
    setEditing(false);
    setErrors({});
    setActionError(null);
    pending.current = "opener";
  }

  const update = (field: MilestoneField) => (event: ChangeEvent<HTMLInputElement>) => {
    const { value } = event.target;
    setDraft((current) => ({ ...current, [field]: value }));
    setErrors((current) => (current[field] ? { ...current, [field]: undefined } : current));
  };

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const found = validateNextMilestone(draft);
    const firstInvalid = MILESTONE_FIELDS.find((field) => found[field] !== undefined);
    setErrors(found);
    setActionError(null);
    if (firstInvalid) {
      pending.current = firstInvalid;
      // Same render: move the focus now (the error does not change which element exists).
      (firstInvalid === "name" ? nameRef : dateRef).current?.focus();
      return;
    }

    submitting.current = true;
    setSaving(true);
    try {
      const saved = await save({ name: draft.name.trim(), dueOn: draft.dueOn.trim() });
      setMilestone(saved);
      setEditing(false);
      setDone(true);
      pending.current = "opener";
    } catch (error) {
      const field = error instanceof ApiError && error.field ? MILESTONE_FIELD_FROM_API[error.field] : undefined;
      if (error instanceof ApiError && field) {
        setErrors({ [field]: error.message });
        pending.current = field;
      } else {
        setActionError(error instanceof ApiError ? error.message : UNEXPECTED_MESSAGE);
        pending.current = "alert";
      }
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  }

  function field(name: MilestoneField, type: "text" | "date") {
    const id = `${idPrefix}-${name}`;
    const errorId = `${id}-error`;
    return (
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-s font-medium">
          {MILESTONE_FIELD_LABELS[name]}
        </label>
        <input
          ref={name === "name" ? nameRef : dateRef}
          id={id}
          name={name}
          type={type}
          value={draft[name]}
          onChange={update(name)}
          required
          maxLength={name === "name" ? MILESTONE_NAME_MAX : undefined}
          aria-invalid={errors[name] ? true : undefined}
          aria-describedby={errors[name] ? errorId : undefined}
          className={`${CONTROL} ${errors[name] ? "border-bad" : "border-hair"}`}
        />
        {errors[name] ? (
          <p id={errorId} role="alert" className="text-s text-bad">
            {errors[name]}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <Panel title="Próximo hito" description="Qué es lo siguiente que entrega el proyecto y cuándo. Cuenta en «Hitos en 7 días» de la cartera.">
      {done ? <Notice tone="ok">Próximo hito guardado.</Notice> : null}
      {editing ? (
        <form aria-label="Editar próximo hito" aria-busy={saving} noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="grid gap-4 md:grid-cols-[2fr_1fr]">
            {field("name", "text")}
            {field("dueOn", "date")}
          </div>
          {actionError ? (
            <div
              ref={alertRef}
              role="alert"
              tabIndex={-1}
              className="rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point"
            >
              {actionError}
            </div>
          ) : null}
          <div className="flex items-center gap-3">
            <Button type="submit" variant="primary" disabled={saving}>
              {saving ? "Guardando…" : "Guardar"}
            </Button>
            <Button disabled={saving} onClick={close}>
              Cancelar
            </Button>
          </div>
        </form>
      ) : (
        <>
          <dl className="grid grid-cols-[2fr_1fr] gap-3.5">
            <div className="flex flex-col gap-1">
              <dt className="text-xs font-medium text-muted">Hito</dt>
              <dd className="text-m">{milestone.name ?? <span className="text-muted">Sin próximo hito</span>}</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-xs font-medium text-muted">Fecha</dt>
              <dd className="flex flex-col text-m tabular-nums">
                {milestone.dueOn ? formatDate(milestone.dueOn) : <span className="text-muted">Sin fecha</span>}
                {daysOverdue > 0 ? (
                  <span className="text-xs font-medium text-bad">{milestoneOverdueText(daysOverdue)}</span>
                ) : null}
              </dd>
            </div>
          </dl>
          <div className="flex flex-col items-start gap-2">
            <Button
              ref={openerRef}
              onClick={open}
              disabled={!milestone.canEdit}
              aria-describedby={milestone.canEdit ? undefined : reasonId}
            >
              Editar próximo hito
            </Button>
            {milestone.canEdit ? null : (
              <p id={reasonId} className="text-s text-muted">
                {NO_PERMISSION}
              </p>
            )}
          </div>
        </>
      )}
    </Panel>
  );
}
