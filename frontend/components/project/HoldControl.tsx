"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { ApiError } from "@/lib/api";
import { holdProject } from "@/lib/start";

export interface HoldControlProps {
  code: string;
  disabled?: boolean;
  /** Called with the reason once the project has been retained. */
  onHeld?: (reason: string) => void;
  /** Tells the parent whether the hold confirmation is open (so it can hide the promote button). */
  onOpenChange?: (open: boolean) => void;
}

type HoldFocusTarget = "reason" | "confirm" | "alert";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const HOLD_LABEL = "Retener";
const HOLD_REASON_MESSAGE = "El campo «Motivo» es obligatorio.";
const CONFIRM_LABEL = "Confirmar retención";
const OK_NOTICE = "rounded-base bg-ok-soft px-3 py-2.5 text-s text-ok focus-visible:outline-2 focus-visible:outline-point";
const ALERT = "rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point";

/**
 * Holds a project: asks for a reason, calls hold and, on success, refreshes the router and
 * replaces itself with «Proyecto retenido.». Holding does not change the phase, so the
 * surrounding panel keeps its promote button.
 * Shared so that PromotePanel and BriefPromotePanel do not duplicate the form.
 */
export function HoldControl({ code, disabled = false, onHeld, onOpenChange }: HoldControlProps) {
  const reasonId = useId();
  const router = useRouter();
  const [retaining, setRetaining] = useState(false);
  const [holdReason, setHoldReason] = useState("");
  const [holdReasonError, setHoldReasonError] = useState(false);
  const [error, setError] = useState<ApiError | string | null>(null);
  const [retained, setRetained] = useState(false);
  const submitting = useRef(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<HoldFocusTarget | null>(null);
  const holdRef = useRef<HTMLButtonElement>(null);
  const holdReasonRef = useRef<HTMLTextAreaElement>(null);
  const holdConfirmRef = useRef<HTMLButtonElement>(null);
  const holdAlertRef = useRef<HTMLDivElement>(null);

  // Focus moves after the render that creates (or re-enables) the target.
  useEffect(() => {
    const target = pending.current;
    if (!target || busy) return;
    pending.current = null;
    const elements = {
      reason: holdReasonRef.current,
      confirm: holdConfirmRef.current,
      alert: holdAlertRef.current,
    };
    elements[target]?.focus();
  });

  useEffect(() => {
    onOpenChange?.(retaining);
  }, [retaining, onOpenChange]);

  function closeHold() {
    setRetaining(false);
    setHoldReason("");
    setHoldReasonError(false);
    setError(null);
  }

  async function confirmHold() {
    if (submitting.current) return;
    const trimmed = holdReason.trim();
    if (trimmed === "") {
      setHoldReasonError(true);
      holdReasonRef.current?.focus();
      return;
    }
    setHoldReasonError(false);
    setError(null);
    submitting.current = true;
    setBusy(true);
    try {
      await holdProject(code, trimmed);
      setRetaining(false);
      setHoldReason("");
      setError(null);
      setRetained(true);
      onHeld?.(trimmed);
      // Server components (header, deliverable) still show the old phase until they are fetched again.
      router.refresh();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught : UNEXPECTED_MESSAGE);
      pending.current = "alert";
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape" && !busy) {
      closeHold();
    }
  }

  if (retained) {
    return (
      <section aria-label="Retención" className="flex flex-col items-start gap-3 rounded-base border border-hair p-3.5">
        <div ref={holdAlertRef} role="status" tabIndex={-1} className={OK_NOTICE}>
          Proyecto retenido.
        </div>
      </section>
    );
  }

  const errorMessage = typeof error === "string" ? error : error?.message;

  return (
    <section aria-label="Retención" className="flex flex-col gap-3 rounded-base border border-hair p-3.5">
      <Button
        ref={holdRef}
        variant="default"
        disabled={disabled || busy}
        onClick={() => {
          setRetaining(true);
          pending.current = "reason";
        }}
      >
        {HOLD_LABEL}
      </Button>
      {retaining ? (
        <div
          role="group"
          aria-label="Confirmar retención"
          onKeyDown={handleKeyDown}
          className="flex flex-col gap-3 rounded-base bg-surface-2 p-3.5"
        >
          <p className="text-s">Indica el motivo de la retención.</p>
          {holdReasonError ? (
            <p id={`${reasonId}-hold-error`} role="alert" className="text-s text-bad">
              {HOLD_REASON_MESSAGE}
            </p>
          ) : null}
          {error ? (
            <div ref={holdAlertRef} role="alert" tabIndex={-1} className={ALERT}>
              <p>{errorMessage}</p>
            </div>
          ) : null}
          <div className="flex flex-col gap-2">
            <label htmlFor={`${reasonId}-hold`} className="text-s font-medium">
              Motivo
            </label>
            <textarea
              ref={holdReasonRef}
              id={`${reasonId}-hold`}
              rows={3}
              value={holdReason}
              onChange={(e) => {
                setHoldReason(e.target.value);
                setHoldReasonError(false);
              }}
              className="w-full rounded-base border border-hair bg-surface px-3 py-2 text-m text-ink"
            />
          </div>
          <div className="flex gap-3">
            <Button ref={holdConfirmRef} variant="primary" disabled={busy} onClick={() => void confirmHold()}>
              {busy ? "Reteniendo…" : CONFIRM_LABEL}
            </Button>
            <Button disabled={busy} onClick={closeHold}>
              Cancelar
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
