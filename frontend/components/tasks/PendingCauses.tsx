"use client";

import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { phaseLabel, validateMissCause, weekRangeLabel, type PendingCause, type TasksApi } from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, placeError } from "./fields";
import type { WriteAndReload } from "./TaskCard";

export type PendingCausesProps = {
  code: string;
  causes: PendingCause[];
  api: TasksApi;
  onWrite: WriteAndReload;
};

/** «Compromisos no cumplidos» (RGB-40): record the miss cause only when the server allows it. */
export function PendingCauses({ code, causes, api, onWrite }: PendingCausesProps) {
  return (
    <ul className="flex min-w-0 flex-col gap-3">
      {causes.map((cause) => (
        <PendingCauseItem key={cause.id} code={code} item={cause} api={api} onWrite={onWrite} />
      ))}
    </ul>
  );
}

function PendingCauseItem({
  code,
  item,
  api,
  onWrite,
}: {
  code: string;
  item: PendingCause;
  api: TasksApi;
  onWrite: WriteAndReload;
}) {
  const [draft, setDraft] = useState("");
  // Version whose cause was saved: until the board is reloaded, the form does not come back.
  const [savedVersion, setSavedVersion] = useState<number | null>(null);
  const [fieldError, setFieldError] = useState<string | undefined>(undefined);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busyRef.current) return;
    const problem = validateMissCause(draft);
    if (problem) {
      setFieldError(problem);
      setFormError(null);
      return;
    }
    busyRef.current = true;
    setBusy(true);
    setFieldError(undefined);
    setFormError(null);
    try {
      const cause = draft.trim();
      await onWrite(
        () => api.recordCause(code, item.task_id, item.week_start, cause),
        "Motivo de incumplimiento registrado",
        item.task_id,
      );
      setSavedVersion(item.version);
      setDraft("");
    } catch (caught) {
      const error = placeError(caught, ["cause"]);
      if (error.field === "cause") setFieldError(error.message);
      else setFormError(error.message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  const error = fieldError;

  return (
    <li className="flex min-w-0 flex-col gap-2 rounded-base border border-hair bg-surface p-3">
      <div className="flex min-w-0 flex-col gap-1">
        <h3 className="wrap-anywhere text-m font-semibold">{item.task_title}</h3>
        <p className="wrap-anywhere text-s text-muted">
          {`Fase ${phaseLabel(item.task_phase)} · ${weekRangeLabel(item.week_start)}`}
        </p>
      </div>
      {savedVersion === item.version ? (
        <p className="text-s text-muted">Motivo registrado.</p>
      ) : item.can_record_cause ? (
        <form
          aria-label={`Registrar motivo de «${item.task_title}»`}
          onSubmit={submit}
          noValidate
          className="flex min-w-0 flex-col gap-2"
        >
          <Field
            id={`cause-${item.id}`}
            label="Motivo de incumplimiento"
            hint="Obligatorio, máximo 1000 caracteres."
            error={error}
          >
            {(control) => (
              <textarea
                {...control}
                rows={2}
                aria-required
                value={draft}
                onChange={(event) => {
                  setDraft(event.target.value);
                  if (error) setFieldError(undefined);
                }}
              />
            )}
          </Field>
          {formError ? <Notice tone="bad">{formError}</Notice> : null}
          <div className="flex min-w-0 flex-wrap gap-2">
            <Button type="submit" size="sm" variant="primary" disabled={busy} onClick={ignoreRepeatSubmit}>
              Registrar motivo
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-s text-muted">Solo el equipo que edita el proyecto puede registrar el motivo.</p>
      )}
    </li>
  );
}
