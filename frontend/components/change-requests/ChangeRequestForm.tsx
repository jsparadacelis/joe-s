"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { ApiError } from "@/lib/api";
import {
  IMPACT_AREAS,
  IMPACT_ARTICLES,
  IMPACT_LABELS,
  validateChangeRequestForm,
  type ChangeRequest,
  type ChangeRequestEdit,
  type ChangeRequestForm as FormValues,
  type DeliverableOption,
  type Impact,
} from "@/lib/change-requests";

export interface ChangeRequestFormProps {
  /** `create` sends the whole form; `edit` sends only the changed fields. */
  mode: "create" | "edit";
  /** Accessible name of the form («Nuevo cambio», «Editar cambio»). */
  label: string;
  /** What the form starts with: empty to create, the saved change to edit. */
  initial: FormValues;
  /** The project's deliverables, offered as affected documents. */
  deliverables: DeliverableOption[];
  /** Sends the form (create) or the changed fields (edit) and returns the saved change. */
  save: (payload: FormValues | ChangeRequestEdit) => Promise<ChangeRequest>;
  /** Called with the change the API returned, once per successful save. */
  onSaved: (change: ChangeRequest) => void;
  /** Only when creating: closes the form without sending. */
  onCancel?: () => void;
}

interface Drafts {
  origin: string;
  cause: string;
  description: string;
  impact: Impact;
  options: string[];
  recommendation: string;
  decision: string;
  /** Ids of the checked deliverables. */
  deliverableIds: string[];
  /** Links and anything that is not a known deliverable, one per line. */
  links: string;
}

type TextField = "origin" | "cause" | "description" | "recommendation" | "decision";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const TEXT_FIELDS: { id: TextField; label: string; multiline: boolean; hint?: string }[] = [
  { id: "origin", label: "Origen", multiline: false },
  { id: "cause", label: "Causa", multiline: true },
  { id: "description", label: "Descripción", multiline: false },
];
const CLOSING_FIELDS: { id: TextField; label: string; multiline: boolean; hint?: string }[] = [
  { id: "recommendation", label: "Recomendación", multiline: true },
  { id: "decision", label: "Decisión", multiline: true, hint: "Opcional." },
];
const FORM_KEYS: (keyof FormValues)[] = [
  "origin",
  "cause",
  "description",
  "impact",
  "options",
  "recommendation",
  "decision",
  "affected_documents",
];
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";
const ALERT = "rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point";
const STATUS = "rounded-base bg-surface-2 px-3 py-2.5 text-s focus-visible:outline-2 focus-visible:outline-point";
const LEGEND = "mb-1.5 text-s font-medium";

function toDrafts(form: FormValues, deliverables: DeliverableOption[]): Drafts {
  const known = new Set(deliverables.map((d) => d.id));
  return {
    origin: form.origin,
    cause: form.cause,
    description: form.description,
    impact: form.impact,
    options: form.options,
    recommendation: form.recommendation,
    decision: form.decision,
    deliverableIds: form.affected_documents.filter((document) => known.has(document)),
    links: form.affected_documents.filter((document) => !known.has(document)).join("\n"),
  };
}

/** The values to send: texts trimmed, unmarked areas empty, blank options and lines dropped. */
function toForm(drafts: Drafts, deliverables: DeliverableOption[]): FormValues {
  const impact = Object.fromEntries(
    IMPACT_AREAS.map((area) => {
      const { applies, description } = drafts.impact[area];
      return [area, applies ? { applies: true, description: description.trim() } : { applies: false, description: "" }];
    }),
  ) as Impact;
  const checked = deliverables.filter((d) => drafts.deliverableIds.includes(d.id)).map((d) => d.id);
  const lines = drafts.links
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
  return {
    origin: drafts.origin.trim(),
    cause: drafts.cause.trim(),
    description: drafts.description.trim(),
    impact,
    options: drafts.options.map((option) => option.trim()).filter((option) => option !== ""),
    recommendation: drafts.recommendation.trim(),
    decision: drafts.decision.trim(),
    affected_documents: [...checked, ...lines],
  };
}

/** The control that takes the focus for a field's error. */
const focusTargetOf = (field: string) =>
  field === "options" ? "options-add" : field === "affected_documents" ? "links" : field;

/** The form field a validation key belongs to (`impact.scope` belongs to `impact`). */
const formKeyOf = (field: string) => field.split(".")[0] as keyof FormValues;

/** One-page form of a change request (RGB-38), to create one or to edit an open one. */
export function ChangeRequestForm({ mode, label, initial, deliverables, save, onSaved, onCancel }: ChangeRequestFormProps) {
  const prefix = useId();
  const [seen, setSeen] = useState(initial);
  const [drafts, setDrafts] = useState<Drafts>(() => toDrafts(initial, deliverables));
  // A new change handed in by the parent (after a save or a transition) replaces the drafts.
  if (seen !== initial) {
    setSeen(initial);
    setDrafts(toDrafts(initial, deliverables));
  }
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pendingFocus = useRef<string | null>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);

  const controlId = (field: string) => `${prefix}-${field.replace(".", "-")}`;

  // Focus moves once the controls are enabled again (a disabled control cannot take it).
  useEffect(() => {
    const target = pendingFocus.current;
    if (!target || busy) return;
    pendingFocus.current = null;
    const element = target === "status" ? statusRef.current : target === "alert" ? alertRef.current : document.getElementById(controlId(target));
    element?.focus();
  });

  function update(changes: Partial<Drafts>, cleared: string[] = []) {
    setDrafts((previous) => ({ ...previous, ...changes }));
    if (cleared.some((field) => field in errors)) {
      setErrors((previous) => Object.fromEntries(Object.entries(previous).filter(([field]) => !cleared.includes(field))));
    }
  }

  function setArea(area: (typeof IMPACT_AREAS)[number], applies: boolean, description: string) {
    update({ impact: { ...drafts.impact, [area]: { applies, description } } }, [`impact.${area}`]);
  }

  /** Whether a server error can go next to a field shown now. */
  function fieldShown(field: string): boolean {
    if (field.startsWith("impact.")) {
      const area = field.slice("impact.".length) as (typeof IMPACT_AREAS)[number];
      return IMPACT_AREAS.includes(area) && drafts.impact[area].applies;
    }
    return ["origin", "cause", "description", "recommendation", "decision", "options", "affected_documents"].includes(field);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    setAlertText(null);
    setStatus(null);
    const values = toForm(drafts, deliverables);
    const changed =
      mode === "create" ? FORM_KEYS : FORM_KEYS.filter((key) => JSON.stringify(values[key]) !== JSON.stringify(initial[key]));
    if (changed.length === 0) {
      setErrors({});
      setStatus("No hay cambios que guardar.");
      return;
    }
    const found = Object.fromEntries(
      Object.entries(validateChangeRequestForm(values)).filter(([field]) => changed.includes(formKeyOf(field))),
    );
    setErrors(found);
    const firstInvalid = Object.keys(found)[0];
    if (firstInvalid) {
      document.getElementById(controlId(focusTargetOf(firstInvalid)))?.focus();
      return;
    }
    const payload = mode === "create" ? values : Object.fromEntries(changed.map((key) => [key, values[key]]));
    submitting.current = true;
    setBusy(true);
    try {
      const saved = await save(payload);
      if (mode === "edit") {
        setStatus("Cambios guardados");
        pendingFocus.current = "status";
      }
      onSaved(saved);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 422 && caught.field && fieldShown(caught.field)) {
        setErrors({ [caught.field]: caught.message });
        pendingFocus.current = focusTargetOf(caught.field);
      } else {
        setAlertText(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
        pendingFocus.current = "alert";
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function describedBy(field: string, hint?: boolean): string | undefined {
    const ids = [hint ? `${controlId(field)}-hint` : null, errors[field] ? `${controlId(field)}-error` : null].filter(Boolean);
    return ids.length > 0 ? ids.join(" ") : undefined;
  }

  const fieldError = (field: string) =>
    errors[field] ? (
      <p id={`${controlId(field)}-error`} className="text-s text-bad">
        {errors[field]}
      </p>
    ) : null;

  function textField({ id, label: text, multiline, hint }: (typeof TEXT_FIELDS)[number]) {
    const common = {
      id: controlId(id),
      value: drafts[id],
      "aria-required": id === "decision" ? undefined : true,
      "aria-invalid": errors[id] ? true : undefined,
      "aria-describedby": describedBy(id, Boolean(hint)),
      className: `${CONTROL} ${errors[id] ? "border-bad" : "border-hair"}`,
      onChange: (e: { target: { value: string } }) => update({ [id]: e.target.value }, [id]),
    };
    return (
      <div key={id} className="flex min-w-0 flex-col gap-1.5">
        <label htmlFor={controlId(id)} className="text-s font-medium">
          {text}
        </label>
        {multiline ? <textarea {...common} rows={3} /> : <input {...common} type="text" />}
        {hint ? (
          <p id={`${controlId(id)}-hint`} className="text-xs text-muted">
            {hint}
          </p>
        ) : null}
        {fieldError(id)}
      </div>
    );
  }

  const optionsError = errors.options;
  const documentsError = errors.affected_documents;

  return (
    <form aria-label={label} noValidate onSubmit={(e) => void submit(e)} className="flex min-w-0 flex-col gap-4">
      <fieldset disabled={busy} className="flex min-w-0 flex-col gap-4 border-0 p-0">
        {TEXT_FIELDS.map(textField)}

        <fieldset className="min-w-0 border-0 p-0">
          <legend className={LEGEND}>Impacto</legend>
          <p className="mb-2 text-xs text-muted">Marca cada área afectada y describe su impacto.</p>
          <ul className="flex flex-col gap-2">
            {IMPACT_AREAS.map((area) => {
              const { applies, description } = drafts.impact[area];
              const field = `impact.${area}`;
              return (
                <li key={area} className="flex min-w-0 flex-col gap-1.5">
                  <label className="inline-flex items-center gap-2 text-m">
                    <input
                      type="checkbox"
                      checked={applies}
                      onChange={(e) => setArea(area, e.target.checked, e.target.checked ? description : "")}
                      className="size-4 accent-point"
                    />
                    {IMPACT_LABELS[area]}
                  </label>
                  {applies ? (
                    <div className="flex min-w-0 flex-col gap-1.5 pl-6">
                      <label htmlFor={controlId(field)} className="text-s font-medium">
                        {`Descripción del impacto en ${IMPACT_ARTICLES[area]}`}
                      </label>
                      <textarea
                        id={controlId(field)}
                        rows={2}
                        value={description}
                        aria-required
                        aria-invalid={errors[field] ? true : undefined}
                        aria-describedby={describedBy(field)}
                        onChange={(e) => setArea(area, true, e.target.value)}
                        className={`${CONTROL} ${errors[field] ? "border-bad" : "border-hair"}`}
                      />
                      {fieldError(field)}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </fieldset>

        <fieldset
          className="min-w-0 border-0 p-0"
          aria-describedby={optionsError ? `${controlId("options")}-error` : undefined}
        >
          <legend className={LEGEND}>Opciones estudiadas</legend>
          <ul className="flex flex-col gap-2">
            {drafts.options.map((option, index) => {
              const id = `${controlId("options")}-${index}`;
              return (
                <li key={index} className="flex min-w-0 flex-col gap-1.5">
                  <label htmlFor={id} className="text-s font-medium">{`Opción ${index + 1}`}</label>
                  <div className="flex min-w-0 items-center gap-2">
                    <input
                      id={id}
                      type="text"
                      value={option}
                      aria-invalid={optionsError ? true : undefined}
                      onChange={(e) =>
                        update({ options: drafts.options.map((o, i) => (i === index ? e.target.value : o)) }, ["options"])
                      }
                      className={`${CONTROL} min-w-0 flex-1 ${optionsError ? "border-bad" : "border-hair"}`}
                    />
                    <Button
                      size="sm"
                      aria-label={`Quitar opción ${index + 1}`}
                      onClick={() => update({ options: drafts.options.filter((_, i) => i !== index) }, ["options"])}
                    >
                      Quitar
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
          <div className="mt-2">
            <Button id={controlId("options-add")} size="sm" onClick={() => update({ options: [...drafts.options, ""] }, ["options"])}>
              Añadir opción
            </Button>
          </div>
          {fieldError("options")}
        </fieldset>

        {CLOSING_FIELDS.map(textField)}

        <fieldset className="min-w-0 border-0 p-0">
          <legend className={LEGEND}>Documentos afectados</legend>
          {deliverables.length > 0 ? (
            <ul className="mb-3 flex flex-col gap-1.5">
              {deliverables.map((deliverable) => (
                <li key={deliverable.id}>
                  <label className="inline-flex min-w-0 items-center gap-2 text-m wrap-anywhere">
                    <input
                      type="checkbox"
                      checked={drafts.deliverableIds.includes(deliverable.id)}
                      onChange={(e) =>
                        update(
                          {
                            deliverableIds: e.target.checked
                              ? [...drafts.deliverableIds, deliverable.id]
                              : drafts.deliverableIds.filter((id) => id !== deliverable.id),
                          },
                          ["affected_documents"],
                        )
                      }
                      className="size-4 shrink-0 accent-point"
                    />
                    {deliverable.name}
                  </label>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mb-3 text-s text-muted">No hay entregables del proyecto para elegir.</p>
          )}
          <div className="flex min-w-0 flex-col gap-1.5">
            <label htmlFor={controlId("links")} className="text-s font-medium">
              Enlaces (uno por línea)
            </label>
            <textarea
              id={controlId("links")}
              rows={3}
              value={drafts.links}
              aria-invalid={documentsError ? true : undefined}
              aria-describedby={[`${controlId("links")}-hint`, documentsError ? `${controlId("affected_documents")}-error` : ""]
                .filter(Boolean)
                .join(" ")}
              onChange={(e) => update({ links: e.target.value }, ["affected_documents"])}
              className={`${CONTROL} ${documentsError ? "border-bad" : "border-hair"}`}
            />
            <p id={`${controlId("links")}-hint`} className="text-xs text-muted">
              Enlaces http:// o https:// a la carpeta del proyecto.
            </p>
            {fieldError("affected_documents")}
          </div>
        </fieldset>
      </fieldset>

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

      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Guardando…" : mode === "create" ? "Registrar cambio" : "Guardar cambios"}
        </Button>
        {onCancel ? (
          <Button onClick={onCancel} disabled={busy}>
            Cancelar
          </Button>
        ) : null}
      </div>
    </form>
  );
}
