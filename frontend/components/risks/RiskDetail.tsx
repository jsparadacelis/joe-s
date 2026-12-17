"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type MouseEvent, type Ref } from "react";
import {
  Field,
  RiskFields,
  draftsOf,
  ignoreRepeatSubmit,
  isRepeatClick,
  placeError,
  validateRiskDrafts,
  type RiskDrafts,
  type RiskErrors,
  type RiskFieldId,
} from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import type { Member } from "@/lib/members";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  EDIT_REASON,
  IMPACT_LABELS,
  KIND_LABELS,
  OWNER_REQUIRED_TO_ACCEPT,
  STATUS_LABELS,
  formatDate,
  lockReason,
  ownerLabel,
  validActions,
  validateDismissalReason,
  type Risk,
  type RiskAction,
  type RiskChanges,
  type RiskTransitionInput,
} from "@/lib/risks";

type FocusTarget = "reason" | "confirm" | "status" | "alert" | { action: RiskAction };

const EDITABLE: readonly RiskFieldId[] = ["description", "impact", "owner_id", "response", "review_on"];

export type RiskDetailProps = {
  risk: Risk;
  members: readonly Member[];
  /** The linked issue (of a risk that occurred) or the risk of origin (of an issue), when they are in the register. */
  linkedIssue: Risk | null;
  originRisk: Risk | null;
  onOpen: (id: string) => void;
  edit: (changes: RiskChanges) => Promise<Risk>;
  transition: (transition: RiskTransitionInput) => Promise<Risk>;
  /** Called with the item the API returned after an edit or a transition. */
  onChanged: (risk: Risk, action?: RiskAction) => void | Promise<void>;
  ref?: Ref<HTMLElement>;
};

/** Why an action of the item cannot run now; `null` when it can. */
function actionReason(risk: Risk, action: RiskAction): string | null {
  if (!risk.permissions.actions.includes(action)) return ACTION_REASONS[action];
  if (action === "accept" && risk.owner_id === null) return OWNER_REQUIRED_TO_ACCEPT;
  return null;
}

/** «Detalle del riesgo o la incidencia»: facts, edition (if allowed) and the valid actions of its status. */
export function RiskDetail({ risk, members, linkedIssue, originRisk, onOpen, edit, transition, onChanged, ref }: RiskDetailProps) {
  const idPrefix = useId();
  const headingId = `${idPrefix}-heading`;
  const [confirming, setConfirming] = useState<"dismiss" | "close" | "occur" | null>(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const reasonRef = useRef<HTMLTextAreaElement>(null);
  // The control that had the focus disappears (actions, confirmation): say where the focus goes next.
  const confirmRef = useRef<HTMLButtonElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const actionRefs = useRef<Partial<Record<RiskAction, HTMLButtonElement | null>>>({});
  const focusAfter = useRef<FocusTarget | null>(null);
  useEffect(() => {
    const target = focusAfter.current;
    if (busy || !target) return;
    focusAfter.current = null;
    const element =
      target === "reason"
        ? reasonRef.current
        : target === "confirm"
          ? confirmRef.current
          : target === "status"
            ? statusRef.current
            : target === "alert"
              ? alertRef.current
              : actionRefs.current[target.action];
    element?.focus();
  });

  const locked = lockReason(risk.status);
  const actions = validActions(risk.kind, risk.status);

  async function run(input: RiskTransitionInput) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setStatus(null);
    setAlertText(null);
    try {
      const updated = await transition(input);
      setConfirming(null);
      setReason("");
      setReasonError(null);
      setStatus("Registro actualizado");
      focusAfter.current = "status";
      await onChanged(updated, input.action);
    } catch (caught) {
      const placed = placeError(caught, input.action === "dismiss" ? ["reason"] : []);
      if (placed.field) {
        setReasonError(placed.message);
        focusAfter.current = "reason";
      } else {
        setConfirming(null);
        setAlertText(placed.message);
        focusAfter.current = "alert";
      }
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  function start(event: MouseEvent, action: RiskAction) {
    if (isRepeatClick(event)) return;
    setStatus(null);
    setAlertText(null);
    if (action === "accept") void run({ action });
    else {
      setConfirming(action);
      focusAfter.current = action === "dismiss" ? "reason" : "confirm";
    }
  }

  function confirmDismiss(event: MouseEvent) {
    if (isRepeatClick(event)) return;
    const problem = validateDismissalReason(reason);
    setReasonError(problem);
    if (problem) {
      reasonRef.current?.focus();
      return;
    }
    void run({ action: "dismiss", reason: reason.trim() });
  }

  function cancel() {
    if (confirming) focusAfter.current = { action: confirming };
    setConfirming(null);
    setReason("");
    setReasonError(null);
  }

  function cancelOnEscape(event: KeyboardEvent) {
    if (event.key === "Escape" && !busy) cancel();
  }

  const reasonId = `${idPrefix}-reason`;
  return (
    <section
      ref={ref}
      aria-label="Detalle del riesgo o la incidencia"
      tabIndex={-1}
      className="flex min-w-0 flex-col gap-3.5 rounded-base border border-hair bg-surface p-[18px] focus-visible:outline-2 focus-visible:outline-point"
    >
      <div className="flex min-w-0 flex-col gap-1">
        <h2 id={headingId} className="text-l font-semibold wrap-anywhere">{`${KIND_LABELS[risk.kind]}: ${risk.description}`}</h2>
        <p className="text-s text-muted">{`v${risk.version} · ${STATUS_LABELS[risk.status]}`}</p>
      </div>

      {linkedIssue || originRisk ? (
        <div className="flex flex-wrap gap-2">
          {linkedIssue ? (
            <Button size="sm" onClick={() => onOpen(linkedIssue.id)}>
              Ver la incidencia enlazada
            </Button>
          ) : null}
          {originRisk ? (
            <Button size="sm" onClick={() => onOpen(originRisk.id)}>
              Ver el riesgo de origen
            </Button>
          ) : null}
        </div>
      ) : null}

      {locked ? <Notice tone="info">{locked}</Notice> : !risk.permissions.can_edit ? <Notice tone="info">{EDIT_REASON}</Notice> : null}

      {risk.permissions.can_edit ? (
        <EditRiskForm risk={risk} members={members} save={edit} onSaved={(saved) => void onChanged(saved)} />
      ) : (
        <dl className="grid min-w-0 gap-x-6 gap-y-3 sm:grid-cols-2">
          <Fact term="Impacto">{IMPACT_LABELS[risk.impact]}</Fact>
          <Fact term="Propietario">{ownerLabel(risk.owner_id, members)}</Fact>
          <Fact term="Fecha de revisión">{risk.review_on ? formatDate(risk.review_on) : "—"}</Fact>
          <Fact term="Respuesta">{risk.response ?? "—"}</Fact>
          {risk.dismissal_reason ? <Fact term="Motivo del descarte">{risk.dismissal_reason}</Fact> : null}
        </dl>
      )}

      {actions.length > 0 && confirming === null ? (
        <div className="flex min-w-0 flex-col gap-2">
          <div className="flex flex-wrap gap-2">
            {actions.map((action) => {
              const why = actionReason(risk, action);
              return (
                <Button
                  key={action}
                  ref={(element) => void (actionRefs.current[action] = element)}
                  variant={action === "accept" ? "primary" : "default"}
                  disabled={why !== null || busy}
                  aria-describedby={why ? `${idPrefix}-why-${action}` : undefined}
                  onClick={(event) => start(event, action)}
                >
                  {ACTION_LABELS[action]}
                </Button>
              );
            })}
          </div>
          {actions.map((action) => {
            const why = actionReason(risk, action);
            return why ? (
              <p key={action} id={`${idPrefix}-why-${action}`} className="text-s text-muted">
                {why}
              </p>
            ) : null;
          })}
        </div>
      ) : null}

      {confirming === "dismiss" ? (
        <fieldset disabled={busy} onKeyDown={cancelOnEscape} className="flex min-w-0 flex-col gap-3 rounded-base border border-hair p-3.5">
          <legend className="px-1 text-m font-semibold">Descartar el riesgo propuesto</legend>
          <Field id={reasonId} label="Motivo del descarte" error={reasonError ?? undefined} hint="Obligatorio: queda guardado con el riesgo.">
            {(control) => (
              <textarea {...control} ref={reasonRef} rows={2} aria-required value={reason} onChange={(e) => setReason(e.target.value)} />
            )}
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={confirmDismiss}>
              Confirmar descarte
            </Button>
            <Button onClick={cancel}>Cancelar</Button>
          </div>
        </fieldset>
      ) : null}

      {confirming === "close" || confirming === "occur" ? (
        <fieldset disabled={busy} onKeyDown={cancelOnEscape} className="flex min-w-0 flex-col gap-3 rounded-base border border-hair p-3.5">
          <legend className="px-1 text-m font-semibold">{confirming === "close" ? "Confirmar cierre" : "Confirmar que ha ocurrido"}</legend>
          <p className="text-s">
            {confirming === "close"
              ? "Una vez cerrado no se podrá reabrir."
              : "El riesgo se cerrará y se creará una incidencia enlazada con sus datos. No se podrá reabrir."}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              ref={confirmRef}
              variant="primary"
              onClick={(event) => {
                if (!isRepeatClick(event)) void run({ action: confirming });
              }}
            >
              {confirming === "close" ? "Confirmar cierre" : "Confirmar"}
            </Button>
            <Button onClick={cancel}>Cancelar</Button>
          </div>
        </fieldset>
      ) : null}

      {status ? (
        <Notice tone="ok" ref={statusRef} tabIndex={-1}>
          {status}
        </Notice>
      ) : null}
      {alertText ? (
        <Notice tone="bad" ref={alertRef} tabIndex={-1}>
          {alertText}
        </Notice>
      ) : null}
    </section>
  );
}

function Fact({ term, children }: { term: string; children: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-s font-medium text-muted">{term}</dt>
      <dd className="min-w-0 text-m wrap-anywhere">{children}</dd>
    </div>
  );
}

type EditRiskFormProps = {
  risk: Risk;
  members: readonly Member[];
  save: (changes: RiskChanges) => Promise<Risk>;
  onSaved: (risk: Risk) => void;
};

/** «Editar riesgo o incidencia»: sends only the changed fields; a cleared response, owner or date is `null`. */
function EditRiskForm({ risk, members, save, onSaved }: EditRiskFormProps) {
  const idPrefix = useId();
  const [seen, setSeen] = useState(risk);
  const [drafts, setDrafts] = useState<RiskDrafts>(() => draftsOf(risk));
  // A new version handed in by the parent replaces the drafts (adjusting state while rendering).
  if (seen !== risk) {
    setSeen(risk);
    setDrafts(draftsOf(risk));
  }
  const [errors, setErrors] = useState<RiskErrors>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const controls = useRef<Partial<Record<RiskFieldId, HTMLElement | null>>>({});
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
    const baseline = draftsOf(risk);
    const changed = EDITABLE.filter((id) => drafts[id].trim() !== baseline[id].trim());
    if (changed.length === 0) {
      setErrors({});
      setStatus("No hay cambios que guardar");
      return;
    }
    const found = validateRiskDrafts(drafts, changed, risk.status !== "proposed");
    setErrors(found);
    const firstInvalid = changed.find((id) => found[id]);
    if (firstInvalid) {
      controls.current[firstInvalid]?.focus();
      return;
    }
    const changes: Record<string, string | null> = {};
    for (const id of changed) {
      const value = drafts[id].trim();
      changes[id] = value === "" ? null : value;
    }
    pending.current = true;
    setBusy(true);
    try {
      const saved = await save(changes as RiskChanges);
      setStatus("Cambios guardados");
      onSaved(saved);
    } catch (caught) {
      const placed = placeError(caught, EDITABLE);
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
    <form aria-label="Editar riesgo o incidencia" noValidate onSubmit={(e) => void submit(e)} className="flex min-w-0 flex-col gap-3">
      <fieldset disabled={busy} className="min-w-0 border-0 p-0">
        <RiskFields
          idPrefix={idPrefix}
          drafts={drafts}
          errors={errors}
          members={members}
          withKind={false}
          onChange={change}
          setRef={(id, element) => void (controls.current[id] = element)}
        />
      </fieldset>
      <div>
        <Button type="submit" disabled={busy} onClick={ignoreRepeatSubmit}>
          {busy ? "Guardando…" : "Guardar cambios"}
        </Button>
      </div>
      {status ? <Notice tone="ok">{status}</Notice> : null}
      {alertText ? <Notice tone="bad">{alertText}</Notice> : null}
    </form>
  );
}
