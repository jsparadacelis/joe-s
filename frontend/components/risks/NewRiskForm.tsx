"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import {
  EMPTY_RISK_DRAFTS,
  RISK_FIELD_IDS,
  RiskFields,
  ignoreRepeatSubmit,
  placeError,
  validateRiskDrafts,
  type RiskDrafts,
  type RiskErrors,
  type RiskFieldId,
} from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import type { Member } from "@/lib/members";
import type { Impact, Risk, RiskInput, RiskKind } from "@/lib/risks";

export type NewRiskFormProps = {
  members: readonly Member[];
  create: (input: RiskInput) => Promise<Risk>;
  onCreated: (risk: Risk) => void;
};

/** «Nuevo riesgo o incidencia»: there is no computed permission to create, so a 403 comes back in the alert. */
export function NewRiskForm({ members, create, onCreated }: NewRiskFormProps) {
  const idPrefix = useId();
  const [drafts, setDrafts] = useState<RiskDrafts>(EMPTY_RISK_DRAFTS);
  const [errors, setErrors] = useState<RiskErrors>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const controls = useRef<Partial<Record<RiskFieldId, HTMLElement | null>>>({});
  // A field the server rejected takes the focus once the controls are enabled again.
  const focusAfter = useRef<RiskFieldId | null>(null);
  useEffect(() => {
    if (busy || !focusAfter.current) return;
    controls.current[focusAfter.current]?.focus();
    focusAfter.current = null;
  });

  function change(id: RiskFieldId, value: string) {
    setDrafts((previous) => ({ ...previous, [id]: value }));
    setErrors((previous) => {
      if (!(id in previous)) return previous;
      const next = { ...previous };
      delete next[id];
      return next;
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    setStatus(null);
    setAlertText(null);
    const found = validateRiskDrafts(drafts, RISK_FIELD_IDS, true);
    setErrors(found);
    const firstInvalid = RISK_FIELD_IDS.find((id) => found[id]);
    if (firstInvalid) {
      controls.current[firstInvalid]?.focus();
      return;
    }
    const input: RiskInput = {
      kind: drafts.kind as RiskKind,
      description: drafts.description.trim(),
      impact: drafts.impact as Impact,
      owner_id: drafts.owner_id,
      response: drafts.response.trim() === "" ? null : drafts.response.trim(),
      review_on: drafts.review_on.trim() === "" ? null : drafts.review_on.trim(),
    };
    pending.current = true;
    setBusy(true);
    try {
      const created = await create(input);
      setDrafts(EMPTY_RISK_DRAFTS);
      setStatus("Registro creado");
      onCreated(created);
    } catch (caught) {
      const placed = placeError(caught, RISK_FIELD_IDS);
      if (placed.field) {
        setErrors({ [placed.field]: placed.message });
        focusAfter.current = placed.field as RiskFieldId;
      } else setAlertText(placed.message);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return (
    <form aria-label="Nuevo riesgo o incidencia" noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-3">
      <fieldset disabled={busy} className="min-w-0 border-0 p-0">
        <RiskFields
          idPrefix={idPrefix}
          drafts={drafts}
          errors={errors}
          members={members}
          withKind
          onChange={change}
          setRef={(id, element) => void (controls.current[id] = element)}
        />
      </fieldset>
      <div>
        <Button type="submit" variant="primary" disabled={busy} onClick={ignoreRepeatSubmit}>
          {busy ? "Registrando…" : "Registrar"}
        </Button>
      </div>
      {status ? <Notice tone="ok">{status}</Notice> : null}
      {alertText ? <Notice tone="bad">{alertText}</Notice> : null}
    </form>
  );
}
