"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { type TasksApi, validateWipLimit } from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, isRepeatClick, placeError } from "./fields";
import type { WriteAndReload } from "./TaskCard";

export type WipLimitFormProps = {
  code: string;
  wipLimit: number;
  api: TasksApi;
  onWrite: WriteAndReload;
};

/** «Cambiar límite» (RGB-40): unfolds the WIP limit field; shown only when the server's `can_edit_wip_limit` allows it. */
export function WipLimitForm(props: WipLimitFormProps) {
  const [open, setOpen] = useState(false);
  return (
    // `contents`: the button sits in the column heading, next to the count, and the panel takes the next line.
    <div className="contents">
      <Button
        size="sm"
        aria-expanded={open}
        aria-controls="wip-limit-panel"
        onClick={(event) => {
          if (!isRepeatClick(event)) setOpen(!open);
        }}
      >
        Cambiar límite
      </Button>
      <div id="wip-limit-panel" hidden={!open} className="min-w-0 basis-full">
        {open ? <LimitForm {...props} onSaved={() => setOpen(false)} /> : null}
      </div>
    </div>
  );
}

function LimitForm({ code, wipLimit, api, onWrite, onSaved }: WipLimitFormProps & { onSaved: () => void }) {
  const [draft, setDraft] = useState(String(wipLimit));
  const [fieldError, setFieldError] = useState<string | undefined>(undefined);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => inputRef.current?.focus(), []);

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
      onSaved();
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
            ref={inputRef}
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
