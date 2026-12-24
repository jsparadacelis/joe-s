"use client";

import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { type TasksApi, validateWipLimit } from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, placeError } from "./fields";
import type { WriteAndReload } from "./TaskCard";

export type WipLimitFormProps = {
  code: string;
  wipLimit: number;
  api: TasksApi;
  onWrite: WriteAndReload;
};

/** The WIP limit of the project (RGB-40): editable only when the server's `can_edit_wip_limit` allows it. */
export function WipLimitForm({ code, wipLimit, api, onWrite }: WipLimitFormProps) {
  const [draft, setDraft] = useState(String(wipLimit));
  const [fieldError, setFieldError] = useState<string | undefined>(undefined);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busyRef.current) return;
    const problem = validateWipLimit(draft);
    if (problem) {
      setFieldError(problem);
      setFormError(null);
      return;
    }
    const limit = Number(draft.trim());
    busyRef.current = true;
    setBusy(true);
    setFieldError(undefined);
    setFormError(null);
    try {
      await onWrite(() => api.setWipLimit(code, limit), "Límite de trabajo en curso actualizado");
      // A failed save leaves the draft the person wrote; only the server's accepted limit replaces it.
      setDraft(String(limit));
    } catch (caught) {
      const placed = placeError(caught, ["limit"]);
      if (placed.field === "limit") setFieldError(placed.message);
      else setFormError(placed.message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  return (
    <form
      aria-label="Editar límite de trabajo en curso"
      onSubmit={submit}
      noValidate
      className="flex min-w-0 flex-col gap-3"
    >
      <Field
        id="wip-limit"
        label="Límite de trabajo en curso"
        hint="Entre 1 y 20 tareas en curso."
        error={fieldError}
      >
        {(control) => (
          <input
            {...control}
            type="number"
            min={1}
            max={20}
            step={1}
            aria-required
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value);
              if (fieldError) setFieldError(undefined);
            }}
          />
        )}
      </Field>
      {formError ? <Notice tone="bad">{formError}</Notice> : null}
      <div className="flex min-w-0 flex-wrap gap-2">
        <Button type="submit" size="sm" variant="primary" disabled={busy} onClick={ignoreRepeatSubmit}>
          Guardar límite
        </Button>
      </div>
    </form>
  );
}
