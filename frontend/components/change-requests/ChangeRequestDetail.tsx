"use client";

import { useEffect, useId, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { ChangeRequestForm } from "@/components/change-requests/ChangeRequestForm";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  DECISION_ACTIONS,
  DECISION_MEDIUMS,
  EDIT_REASON,
  IMPACT_AREAS,
  IMPACT_LABELS,
  MEDIUM_LABELS,
  STATUS_LABELS,
  TRANSITIONS_BY_STATUS,
  formOf,
  isWebLink,
  lockReason,
  validateDecision,
  type ChangeAction,
  type ChangeRequest,
  type ChangeRequestsApi,
  type DecisionMedium,
  type DeliverableOption,
} from "@/lib/change-requests";

export interface ChangeRequestDetailProps {
  code: string;
  change: ChangeRequest;
  deliverables: DeliverableOption[];
  api: ChangeRequestsApi;
  /** Each new value moves the focus to the detail (it opens, or its row is clicked again). */
  focusToken?: number;
  /** Called with the change the API returned after an edit or a transition. */
  onUpdated: (change: ChangeRequest) => void;
  onClose: () => void;
}

type DecisionField = "decision_date" | "decision_medium";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";
const ALERT = "rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point";
const STATUS = "rounded-base bg-surface-2 px-3 py-2.5 text-s focus-visible:outline-2 focus-visible:outline-point";
const formatDate = (iso: string) => iso.split("-").reverse().join("/");
const empty = <span className="text-muted">Sin rellenar</span>;

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-s font-medium text-muted">{label}</dt>
      <dd className="min-w-0 text-m wrap-anywhere">{children}</dd>
    </div>
  );
}

/** Every field of the change, read-only. */
function ReadOnlyFields({ change, deliverables }: { change: ChangeRequest; deliverables: DeliverableOption[] }) {
  const names = new Map(deliverables.map((d) => [d.id, d.name]));
  const areas = IMPACT_AREAS.filter((area) => change.impact[area]?.applies);
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      <Field label="Origen">{change.origin || empty}</Field>
      <Field label="Causa">{change.cause || empty}</Field>
      <Field label="Descripción">{change.description || empty}</Field>
      <Field label="Impacto">
        {areas.length === 0 ? (
          <span className="text-muted">Sin áreas afectadas</span>
        ) : (
          <ul className="flex flex-col gap-1">
            {areas.map((area) => (
              <li key={area}>
                <span className="font-medium">{IMPACT_LABELS[area]}</span>
                {": "}
                <span>{change.impact[area].description}</span>
              </li>
            ))}
          </ul>
        )}
      </Field>
      <Field label="Opciones estudiadas">
        {change.options.length === 0 ? (
          empty
        ) : (
          <ul className="list-disc pl-5">
            {change.options.map((option, index) => (
              <li key={index}>{option}</li>
            ))}
          </ul>
        )}
      </Field>
      <Field label="Recomendación">{change.recommendation || empty}</Field>
      <Field label="Decisión">{change.decision || <span className="text-muted">Sin decisión escrita</span>}</Field>
      <Field label="Documentos afectados">
        {change.affected_documents.length === 0 ? (
          empty
        ) : (
          <ul className="flex flex-col gap-0.5">
            {change.affected_documents.map((item) => (
              <li key={item} className="min-w-0">
                {names.has(item) ? (
                  names.get(item)
                ) : isWebLink(item) ? (
                  <a href={item} target="_blank" rel="noopener noreferrer" className="font-medium text-ink underline">
                    {item}
                  </a>
                ) : (
                  <span className="text-muted">{`Entregable ${item}`}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Field>
      {change.decision_date ? <Field label="Fecha de la decisión">{formatDate(change.decision_date)}</Field> : null}
      {change.decision_medium ? (
        <Field label="Medio de la decisión">{MEDIUM_LABELS[change.decision_medium] ?? change.decision_medium}</Field>
      ) : null}
      {change.decided_by ? <Field label="Registrada por">{change.decided_by}</Field> : null}
    </dl>
  );
}

/** Detail of a change request (RGB-38): its fields, the edit form, the transitions and the promoter's decision. */
export function ChangeRequestDetail({ code, change, deliverables, api, focusToken, onUpdated, onClose }: ChangeRequestDetailProps) {
  const prefix = useId();
  const regionRef = useRef<HTMLElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const actionRefs = useRef<Partial<Record<ChangeAction, HTMLButtonElement | null>>>({});
  // A transition may remove the button that fired it: the focus then goes to its outcome, never to the page body.
  const [statusToken, setStatusToken] = useState(0);
  const busy = useRef(false);
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [deciding, setDeciding] = useState<ChangeAction | null>(null);
  const [decision, setDecision] = useState({ decision_date: "", decision_medium: "" });
  const [decisionErrors, setDecisionErrors] = useState<Partial<Record<DecisionField, string>>>({});
  const initialForm = useMemo(() => formOf(change), [change]);

  useEffect(() => {
    if (focusToken) regionRef.current?.focus();
  }, [focusToken]);

  useEffect(() => {
    if (alertText) alertRef.current?.focus();
  }, [alertText]);

  useEffect(() => {
    if (statusToken) statusRef.current?.focus();
  }, [statusToken]);

  const locked = lockReason(change.status);
  const readOnlyReason = locked ?? (change.permissions.can_edit ? null : EDIT_REASON);
  const transitions = TRANSITIONS_BY_STATUS[change.status] ?? [];
  const reasonIds = new Map<string, string>();
  for (const action of transitions) {
    if (!change.permissions.actions.includes(action) && !reasonIds.has(ACTION_REASONS[action])) {
      reasonIds.set(ACTION_REASONS[action], `${prefix}-reason-${action}`);
    }
  }

  async function run(action: ChangeAction, withDecision?: { decision_date: string; decision_medium: DecisionMedium }) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setStatus(null);
    setAlertText(null);
    try {
      const updated = withDecision
        ? await api.transition(code, change.id, action, withDecision)
        : await api.transition(code, change.id, action);
      setDeciding(null);
      setStatus("Cambio actualizado");
      setStatusToken((token) => token + 1);
      onUpdated(updated);
    } catch (caught) {
      const field = caught instanceof ApiError ? caught.field : undefined;
      if (caught instanceof ApiError && caught.status === 422 && withDecision && (field === "decision_date" || field === "decision_medium")) {
        setDecisionErrors({ [field]: caught.message });
        document.getElementById(`${prefix}-${field}`)?.focus();
      } else {
        setAlertText(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
      }
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  function onAction(event: MouseEvent, action: ChangeAction) {
    // The second click of a double click never fires a transition.
    if (event.detail > 1) return;
    if (DECISION_ACTIONS.includes(action)) {
      setDeciding(action);
      setDecision({ decision_date: "", decision_medium: "" });
      setDecisionErrors({});
      setAlertText(null);
      return;
    }
    void run(action);
  }

  function onConfirm(event: MouseEvent) {
    if (event.detail > 1 || !deciding) return;
    const problems = validateDecision(decision);
    setDecisionErrors(problems);
    const first = (["decision_date", "decision_medium"] as const).find((field) => problems[field]);
    if (first) {
      document.getElementById(`${prefix}-${first}`)?.focus();
      return;
    }
    void run(deciding, { decision_date: decision.decision_date.trim(), decision_medium: decision.decision_medium as DecisionMedium });
  }

  const decisionField = (field: DecisionField) => ({
    id: `${prefix}-${field}`,
    "aria-required": true,
    "aria-invalid": decisionErrors[field] ? true : undefined,
    "aria-describedby": decisionErrors[field] ? `${prefix}-${field}-error` : undefined,
    className: `${CONTROL} ${decisionErrors[field] ? "border-bad" : "border-hair"}`,
  });

  const decisionError = (field: DecisionField) =>
    decisionErrors[field] ? (
      <p id={`${prefix}-${field}-error`} className="text-s text-bad">
        {decisionErrors[field]}
      </p>
    ) : null;

  return (
    <section
      ref={regionRef}
      aria-label="Detalle del cambio"
      tabIndex={-1}
      className="flex min-w-0 flex-col gap-3.5 rounded-base border border-hair bg-surface p-[18px] focus-visible:outline-2 focus-visible:outline-point"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 className="text-l font-semibold wrap-anywhere">{`Cambio: ${change.description}`}</h2>
          <p className="text-s text-muted">{`v${change.version} · ${STATUS_LABELS[change.status]}`}</p>
        </div>
        <Button size="sm" onClick={onClose}>
          Cerrar
        </Button>
      </div>

      {status ? (
        <div ref={statusRef} role="status" tabIndex={-1} className={STATUS}>
          {status}
        </div>
      ) : null}
      {alertText ? (
        <div ref={alertRef} role="alert" tabIndex={-1} className={ALERT}>
          {alertText}
        </div>
      ) : null}

      {transitions.length > 0 ? (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap gap-2">
            {transitions.map((action) => {
              const allowed = change.permissions.actions.includes(action);
              return (
                <Button
                  key={action}
                  ref={(element: HTMLButtonElement | null) => {
                    actionRefs.current[action] = element;
                  }}
                  variant={allowed ? "primary" : "default"}
                  disabled={!allowed || pending}
                  aria-describedby={allowed ? undefined : reasonIds.get(ACTION_REASONS[action])}
                  onClick={(event) => onAction(event, action)}
                >
                  {ACTION_LABELS[action]}
                </Button>
              );
            })}
          </div>
          {[...reasonIds].map(([reason, id]) => (
            <p key={id} id={id} className="text-s text-muted">
              {reason}
            </p>
          ))}
        </div>
      ) : null}

      {deciding ? (
        <fieldset disabled={pending} className="flex min-w-0 flex-col gap-3 rounded-base border border-hair p-3.5">
          <legend className="px-1 text-s font-semibold">Registrar decisión del promotor</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex min-w-0 flex-col gap-1.5">
              <label htmlFor={`${prefix}-decision_date`} className="text-s font-medium">
                Fecha de la decisión
              </label>
              <input
                {...decisionField("decision_date")}
                type="date"
                value={decision.decision_date}
                onChange={(e) => setDecision((previous) => ({ ...previous, decision_date: e.target.value }))}
              />
              {decisionError("decision_date")}
            </div>
            <div className="flex min-w-0 flex-col gap-1.5">
              <label htmlFor={`${prefix}-decision_medium`} className="text-s font-medium">
                Medio de la decisión
              </label>
              <select
                {...decisionField("decision_medium")}
                value={decision.decision_medium}
                onChange={(e) => setDecision((previous) => ({ ...previous, decision_medium: e.target.value }))}
              >
                <option value="">Elige el medio</option>
                {DECISION_MEDIUMS.map((medium) => (
                  <option key={medium} value={medium}>
                    {MEDIUM_LABELS[medium]}
                  </option>
                ))}
              </select>
              {decisionError("decision_medium")}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={onConfirm}>
              {deciding === "approve" ? "Confirmar aprobación" : "Confirmar rechazo"}
            </Button>
            <Button
              onClick={() => {
                const opener = deciding;
                setDeciding(null);
                actionRefs.current[opener]?.focus();
              }}
            >
              Cancelar
            </Button>
          </div>
        </fieldset>
      ) : null}

      {readOnlyReason ? <Notice tone="info">{readOnlyReason}</Notice> : null}

      {readOnlyReason ? (
        <ReadOnlyFields change={change} deliverables={deliverables} />
      ) : (
        <div className="flex flex-col gap-2">
          <h3 className="text-m font-semibold">Editar cambio</h3>
          <ChangeRequestForm
            mode="edit"
            label="Editar cambio"
            initial={initialForm}
            deliverables={deliverables}
            save={(payload) => api.edit(code, change.id, payload)}
            onSaved={onUpdated}
          />
        </div>
      )}
    </section>
  );
}
