"use client";

import { useRef, useState, type FormEvent } from "react";
import { Field, ignoreRepeatSubmit, placeError } from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { addDays, validateExpectedResumption } from "@/lib/municipal";

/** Days ahead proposed as the authority's expected answer (the person can change it). */
const PROPOSED_WAIT_DAYS = 30;

export type ExpectedResumptionFormProps = {
  /** Accessible name of the form. */
  name: string;
  idPrefix: string;
  today: string;
  submitLabel: string;
  /** While set, the submit is disabled and the reason is shown (and describes the button). */
  disabledReason?: string | null;
  /** Sends the date; rejects with the server's error. */
  onSubmit: (expectedResumption: string) => Promise<void>;
};

/**
 * Presenting the procedure or a correction opens the authority wait pause, which needs the date the answer is
 * expected (RGB-37): the form proposes today + 30 days.
 */
export function ExpectedResumptionForm({ name, idPrefix, today, submitLabel, disabledReason, onSubmit }: ExpectedResumptionFormProps) {
  const [draft, setDraft] = useState(() => addDays(today, PROPOSED_WAIT_DAYS));
  const [error, setError] = useState<string | undefined>();
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const id = `${idPrefix}-expected-resumption`;
  const reasonId = `${idPrefix}-reason`;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending || disabledReason) return;
    setAlert(null);
    const problem = validateExpectedResumption(draft, today);
    setError(problem ?? undefined);
    if (problem) {
      input.current?.focus();
      return;
    }
    setPending(true);
    try {
      await onSubmit(draft.trim());
    } catch (caught) {
      const placed = placeError(caught, ["expected_resumption"]);
      if (placed.field) {
        setError(placed.message);
        input.current?.focus();
      } else setAlert(placed.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label={name} noValidate onSubmit={submit} className="flex min-w-0 flex-col gap-3">
      <p className="text-s text-muted">El plan de tiempos queda en pausa hasta que responda el ayuntamiento.</p>
      <Field id={id} label="Fecha prevista de respuesta" error={error} className="max-w-xs">
        {(control) => (
          <input {...control} ref={input} type="date" aria-required value={draft} onChange={(e) => setDraft(e.target.value)} />
        )}
      </Field>
      {alert ? <Notice tone="bad">{alert}</Notice> : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="submit"
          variant="primary"
          disabled={pending || Boolean(disabledReason)}
          aria-describedby={disabledReason ? reasonId : undefined}
          onClick={ignoreRepeatSubmit}
        >
          {submitLabel}
        </Button>
        {disabledReason ? (
          <p id={reasonId} className="text-s text-muted">
            {disabledReason}
          </p>
        ) : null}
      </div>
    </form>
  );
}
