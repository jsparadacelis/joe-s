"use client";

import type { ReactNode } from "react";
import { ApiError } from "@/lib/api";
import type { Member } from "@/lib/members";
import {
  IMPACTS,
  IMPACT_LABELS,
  KIND_LABELS,
  RISK_KINDS,
  ownerLabel,
  validateOwner,
  validateReviewOn,
  validateRiskDescription,
  validateRiskResponse,
  type Risk,
} from "@/lib/risks";

/** Parts shared by the risk forms and the decisions register (RGB-39). */

export const CONTROL = "w-full min-w-0 rounded-base border bg-surface px-3 py-2 text-m text-ink";
const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/** Ignores the second click of a double click (RGB-36 tester finding): a keyboard click has detail 0. */
export const isRepeatClick = (event: { detail: number }) => event.detail >= 2;

/**
 * On a submit button: the second click of a double click does not submit again. Without it, once the first request
 * has finished, the repeated click sent the emptied form and replaced the success notice with errors (Tester, build).
 */
export const ignoreRepeatSubmit = (event: { detail: number; preventDefault: () => void }) => {
  if (isRepeatClick(event)) event.preventDefault();
};

/** Where a failed write is shown: next to a field (422 naming one of `fields`) or in an alert. */
export function placeError(caught: unknown, fields: readonly string[]): { field?: string; message: string } {
  if (caught instanceof ApiError) {
    if (caught.status === 422 && caught.field && fields.includes(caught.field)) return { field: caught.field, message: caught.message };
    return { message: caught.message };
  }
  return { message: UNEXPECTED_MESSAGE };
}

export type FieldProps = {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  className?: string;
  children: (control: {
    id: string;
    "aria-invalid": true | undefined;
    "aria-describedby": string | undefined;
    className: string;
  }) => ReactNode;
};

/** A label, its control (render prop with the accessible attributes) and the error next to it. */
export function Field({ id, label, error, hint, className = "", children }: FieldProps) {
  const described = [hint ? `${id}-hint` : null, error ? `${id}-error` : null].filter(Boolean).join(" ");
  return (
    <div className={`flex min-w-0 flex-col gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-s font-medium">
        {label}
      </label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": described || undefined,
        className: `${CONTROL} ${error ? "border-bad" : "border-hair"}`,
      })}
      {hint ? (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-s text-bad">
          {error}
        </p>
      ) : null}
    </div>
  );
}

// --- Risk fields, shared by «Nuevo riesgo o incidencia» and «Editar riesgo o incidencia» ---

export type RiskFieldId = "kind" | "description" | "impact" | "owner_id" | "response" | "review_on";
export type RiskDrafts = Record<RiskFieldId, string>;
export type RiskErrors = Partial<Record<RiskFieldId, string>>;

export const RISK_FIELD_IDS: readonly RiskFieldId[] = ["kind", "description", "impact", "owner_id", "response", "review_on"];

export const EMPTY_RISK_DRAFTS: RiskDrafts = {
  kind: "risk",
  description: "",
  impact: "medium",
  owner_id: "",
  response: "",
  review_on: "",
};

export function draftsOf(risk: Risk): RiskDrafts {
  return {
    kind: risk.kind,
    description: risk.description,
    impact: risk.impact,
    owner_id: risk.owner_id ?? "",
    response: risk.response ?? "",
    review_on: risk.review_on ?? "",
  };
}

/** Client validation of the given fields; `ownerRequired` is false only while a proposal waits for an owner. */
export function validateRiskDrafts(drafts: RiskDrafts, ids: readonly RiskFieldId[], ownerRequired: boolean): RiskErrors {
  const errors: RiskErrors = {};
  for (const id of ids) {
    const problem =
      id === "description"
        ? validateRiskDescription(drafts.description)
        : id === "response"
          ? validateRiskResponse(drafts.response)
          : id === "review_on"
            ? validateReviewOn(drafts.review_on)
            : id === "owner_id" && ownerRequired
              ? validateOwner(drafts.owner_id)
              : null;
    if (problem) errors[id] = problem;
  }
  return errors;
}

export type RiskFieldsProps = {
  idPrefix: string;
  drafts: RiskDrafts;
  errors: RiskErrors;
  members: readonly Member[];
  /** «Tipo» only when creating: the kind of an item never changes. */
  withKind: boolean;
  onChange: (id: RiskFieldId, value: string) => void;
  setRef: (id: RiskFieldId, element: HTMLElement | null) => void;
};

export function RiskFields({ idPrefix, drafts, errors, members, withKind, onChange, setRef }: RiskFieldsProps) {
  const id = (field: RiskFieldId) => `${idPrefix}-${field}`;
  const choosable = members.filter((m) => m.status !== "revoked");
  // An owner who is no longer choosable (revoked or unknown) still shows as the current value.
  const current = drafts.owner_id;
  const extraOwner = current !== "" && !choosable.some((m) => m.id === current) ? current : null;
  const change = (field: RiskFieldId) => (e: { target: { value: string } }) => onChange(field, e.target.value);
  return (
    <div className="grid min-w-0 gap-3 sm:grid-cols-2">
      {withKind ? (
        <Field id={id("kind")} label="Tipo" error={errors.kind}>
          {(control) => (
            <select {...control} ref={(el) => setRef("kind", el)} value={drafts.kind} onChange={change("kind")}>
              {RISK_KINDS.map((kind) => (
                <option key={kind} value={kind}>
                  {KIND_LABELS[kind]}
                </option>
              ))}
            </select>
          )}
        </Field>
      ) : null}
      <Field id={id("impact")} label="Impacto" error={errors.impact}>
        {(control) => (
          <select {...control} ref={(el) => setRef("impact", el)} value={drafts.impact} onChange={change("impact")}>
            {IMPACTS.map((impact) => (
              <option key={impact} value={impact}>
                {IMPACT_LABELS[impact]}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Field id={id("description")} label="Descripción" error={errors.description} className="sm:col-span-2">
        {(control) => (
          <textarea
            {...control}
            ref={(el) => setRef("description", el)}
            rows={3}
            aria-required
            value={drafts.description}
            onChange={change("description")}
          />
        )}
      </Field>
      <Field id={id("owner_id")} label="Propietario" error={errors.owner_id}>
        {(control) => (
          <select {...control} ref={(el) => setRef("owner_id", el)} value={drafts.owner_id} onChange={change("owner_id")}>
            <option value="">Elige a una persona</option>
            {choosable.map((m) => (
              <option key={m.id} value={m.id}>
                {m.email}
              </option>
            ))}
            {extraOwner ? <option value={extraOwner}>{ownerLabel(extraOwner, members)}</option> : null}
          </select>
        )}
      </Field>
      <Field id={id("review_on")} label="Fecha de revisión" error={errors.review_on}>
        {(control) => (
          <input {...control} ref={(el) => setRef("review_on", el)} type="date" value={drafts.review_on} onChange={change("review_on")} />
        )}
      </Field>
      <Field id={id("response")} label="Respuesta" error={errors.response} className="sm:col-span-2">
        {(control) => (
          <textarea {...control} ref={(el) => setRef("response", el)} rows={2} value={drafts.response} onChange={change("response")} />
        )}
      </Field>
    </div>
  );
}
