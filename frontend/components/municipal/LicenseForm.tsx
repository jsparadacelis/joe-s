"use client";

import { useRef, useState, type FormEvent } from "react";
import { Field, ignoreRepeatSubmit, placeError } from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { splitLines, validateConditionLines } from "@/lib/municipal";

export type LicenseFormProps = {
  onSubmit: (conditions: string[]) => Promise<void>;
};

/** «Conceder licencia» (RGB-37): the license is recorded with its conditions, one per line, at least one. */
export function LicenseForm({ onSubmit }: LicenseFormProps) {
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const control = useRef<HTMLTextAreaElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    setAlert(null);
    const problem = validateConditionLines(draft);
    setError(problem ?? undefined);
    if (problem) {
      control.current?.focus();
      return;
    }
    setPending(true);
    try {
      await onSubmit(splitLines(draft));
    } catch (caught) {
      const placed = placeError(caught, ["conditions"]);
      if (placed.field) {
        setError(placed.message);
        control.current?.focus();
      } else setAlert(placed.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label="Conceder licencia" noValidate onSubmit={submit} className="flex min-w-0 flex-col gap-3">
      <Field id="municipal-license-conditions" label="Condiciones (una por línea)" error={error}>
        {(props) => <textarea {...props} ref={control} rows={4} aria-required value={draft} onChange={(e) => setDraft(e.target.value)} />}
      </Field>
      {alert ? <Notice tone="bad">{alert}</Notice> : null}
      <div>
        <Button type="submit" variant="primary" disabled={pending} onClick={ignoreRepeatSubmit}>
          Registrar licencia
        </Button>
      </div>
    </form>
  );
}
