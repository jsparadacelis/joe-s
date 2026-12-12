"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { ApiError } from "@/lib/api";
import {
  PACKAGE_FIELD_IDS,
  PACKAGE_FIELD_LABELS,
  parseCost,
  parseLines,
  savePreliminaryPackage,
  validatePreliminaryField,
  type PackageFieldId,
  type PreliminaryPackage,
  type PreliminaryUpdate,
} from "@/lib/preliminary";

export interface PreliminaryFormProps {
  preliminaryPackage: PreliminaryPackage;
  /** Saves the changed points; replaceable in tests. */
  save?: (update: PreliminaryUpdate) => Promise<PreliminaryPackage>;
  /** Called with the package the API returned, once per successful save. */
  onSaved?: (pkg: PreliminaryPackage) => void;
}

type Drafts = Record<PackageFieldId, string>;
type FocusTarget = PackageFieldId | "status" | "alert";
type Control = HTMLInputElement | HTMLTextAreaElement;

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const DATE_INCOMPLETE = "La fecha de aprobación debe ser una fecha real con el formato AAAA-MM-DD, entre los años 2000 y 2100.";
const LISTS: readonly PackageFieldId[] = ["alternatives", "materiality_links"];
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";
const ALERT = "rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point";
const STATUS = "rounded-base bg-surface-2 px-3 py-2.5 text-s focus-visible:outline-2 focus-visible:outline-point";
const euros = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", maximumFractionDigits: 2 });
const formatDate = (iso: string) => iso.split("-").reverse().join("/");

function toDrafts(pkg: PreliminaryPackage): Drafts {
  const { fields } = pkg;
  return {
    alternatives: fields.alternatives.join("\n"),
    target_cost: fields.target_cost === null ? "" : String(fields.target_cost),
    materiality_links: fields.materiality_links.join("\n"),
    client_approval: fields.client_approval?.date ?? "",
  };
}

function hint(pkg: PreliminaryPackage, id: PackageFieldId): string {
  if (id === "alternatives") return "Obligatorio: una por línea.";
  if (id === "materiality_links") return "Obligatorio: enlaces http o https a la carpeta oficial, una por línea.";
  if (id === "target_cost") return "Obligatorio: importe en euros, con punto decimal.";
  const approval = pkg.fields.client_approval;
  return approval
    ? `Obligatorio: fecha en que el cliente aprobó el anteproyecto. Registrada por ${approval.registered_by}.`
    : "Obligatorio: fecha en que el cliente aprobó el anteproyecto.";
}

function changed(id: PackageFieldId, draft: string, baseline: string): boolean {
  if (LISTS.includes(id)) return JSON.stringify(parseLines(draft)) !== JSON.stringify(parseLines(baseline));
  return draft.trim() !== baseline.trim();
}

function valueToSend(id: PackageFieldId, draft: string): unknown {
  if (LISTS.includes(id)) return parseLines(draft);
  if (id === "target_cost") return parseCost(draft);
  const date = draft.trim();
  return date === "" ? null : { date };
}

/** Read-only value of a point. */
function ReadOnlyValue({ pkg, id }: { pkg: PreliminaryPackage; id: PackageFieldId }) {
  const { fields } = pkg;
  const empty = <span className="text-muted">Sin rellenar</span>;
  if (id === "alternatives") {
    if (fields.alternatives.length === 0) return empty;
    return (
      <ul className="list-disc pl-5">
        {fields.alternatives.map((alternative, i) => (
          <li key={i}>{alternative}</li>
        ))}
      </ul>
    );
  }
  if (id === "materiality_links") {
    if (fields.materiality_links.length === 0) return empty;
    return (
      <ul className="flex flex-col gap-0.5">
        {fields.materiality_links.map((link, i) => (
          <li key={i} className="min-w-0 break-all">
            <a href={link} target="_blank" rel="noopener noreferrer" className="font-medium text-ink underline">
              {link}
            </a>
          </li>
        ))}
      </ul>
    );
  }
  if (id === "target_cost") return fields.target_cost === null ? empty : <>{euros.format(fields.target_cost)}</>;
  const approval = fields.client_approval;
  return approval ? <>{`${formatDate(approval.date)} · registrada por ${approval.registered_by}`}</> : empty;
}

/** The four points of the preliminary package: editable in phase 3 with edition of the project, read-only otherwise. */
export function PreliminaryForm({ preliminaryPackage: incoming, save, onSaved }: PreliminaryFormProps) {
  const idPrefix = useId();
  const router = useRouter();
  const [current, setCurrent] = useState(incoming);
  const [seen, setSeen] = useState(incoming);
  const [drafts, setDrafts] = useState<Drafts>(() => toDrafts(incoming));
  // A new package handed in by the parent replaces the one held here (adjusting state while rendering).
  if (seen !== incoming) {
    setSeen(incoming);
    setCurrent(incoming);
    setDrafts(toDrafts(incoming));
  }
  const [errors, setErrors] = useState<Partial<Record<PackageFieldId, string>>>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pending = useRef<FocusTarget | null>(null);
  const controlRefs = useRef<Partial<Record<PackageFieldId, Control | null>>>({});
  const statusRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);

  // Focus moves once the controls are enabled again (a disabled control cannot take it).
  useEffect(() => {
    const target = pending.current;
    if (!target || busy) return;
    pending.current = null;
    const element = target === "status" ? statusRef.current : target === "alert" ? alertRef.current : controlRefs.current[target];
    element?.focus();
  });

  const editable = current.permissions.can_edit && !locked;
  const doSave = save ?? ((update: PreliminaryUpdate) => savePreliminaryPackage(current.code, update));
  const baseline = toDrafts(current);

  function edit(id: PackageFieldId, value: string) {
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
    if (submitting.current) return;
    setAlertText(null);
    const changedIds = PACKAGE_FIELD_IDS.filter((id) => changed(id, drafts[id], baseline[id]));
    if (changedIds.length === 0) {
      setErrors({});
      setStatus("No hay cambios que guardar");
      return;
    }
    const found: Partial<Record<PackageFieldId, string>> = {};
    for (const id of changedIds) {
      // A half-typed date reads as empty: it must not erase the previous date.
      const badDate = id === "client_approval" && (controlRefs.current[id] as HTMLInputElement | null)?.validity?.badInput;
      const problem = badDate ? DATE_INCOMPLETE : validatePreliminaryField(id, drafts[id]);
      if (problem) found[id] = problem;
    }
    const firstInvalid = changedIds.find((id) => found[id]);
    setErrors(found);
    if (firstInvalid) {
      setStatus(null);
      controlRefs.current[firstInvalid]?.focus();
      return;
    }
    const fields: Record<string, unknown> = {};
    for (const id of changedIds) fields[id] = valueToSend(id, drafts[id]);
    submitting.current = true;
    setStatus(null);
    setBusy(true);
    try {
      const saved = await doSave({ fields } as PreliminaryUpdate);
      setCurrent(saved);
      setDrafts(toDrafts(saved));
      setStatus("Paquete guardado");
      pending.current = "status";
      onSaved?.(saved);
    } catch (caught) {
      if (
        caught instanceof ApiError &&
        caught.status === 422 &&
        caught.code === "invalid_field" &&
        caught.field &&
        (PACKAGE_FIELD_IDS as readonly string[]).includes(caught.field)
      ) {
        const field = caught.field as PackageFieldId;
        setErrors({ [field]: caught.message });
        pending.current = field;
      } else {
        setAlertText(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
        pending.current = "alert";
        if (caught instanceof ApiError && caught.status === 403) setLocked(true);
        if (caught instanceof ApiError && caught.status === 409 && caught.code === "package_not_editable") {
          setLocked(true);
          setStale(true);
        }
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const notices = (
    <>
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
      {stale ? (
        <div>
          <Button variant="primary" onClick={() => router.refresh()}>
            Recargar
          </Button>
        </div>
      ) : null}
    </>
  );

  if (!editable) {
    return (
      <div className="flex flex-col gap-3">
        {notices}
        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {PACKAGE_FIELD_IDS.map((id) => (
            <div key={id} className="flex min-w-0 flex-col gap-0.5">
              <dt className="text-s font-medium text-muted">{PACKAGE_FIELD_LABELS[id]}</dt>
              <dd className="min-w-0 break-words text-m">
                <ReadOnlyValue pkg={current} id={id} />
              </dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <form aria-label="Paquete de anteproyecto" noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-3">
        <fieldset disabled={busy} className="grid min-w-0 gap-3 border-0 p-0 sm:grid-cols-2">
          {PACKAGE_FIELD_IDS.map((id) => {
            const controlId = `${idPrefix}-${id}`;
            const error = errors[id];
            const common = {
              id: controlId,
              "aria-required": true,
              "aria-invalid": error ? true : undefined,
              "aria-describedby": error ? `${controlId}-hint ${controlId}-error` : `${controlId}-hint`,
              className: `${CONTROL} ${error ? "border-bad" : "border-hair"}`,
            } as const;
            const onChange = (e: { target: { value: string } }) => edit(id, e.target.value);
            const setRef = (el: Control | null) => void (controlRefs.current[id] = el);
            return (
              <div key={id} className={`flex min-w-0 flex-col gap-1.5 ${LISTS.includes(id) ? "sm:col-span-2" : ""}`}>
                <label htmlFor={controlId} className="text-s font-medium">
                  {PACKAGE_FIELD_LABELS[id]}
                </label>
                {LISTS.includes(id) ? (
                  <textarea {...common} ref={setRef} rows={3} value={drafts[id]} onChange={onChange} />
                ) : (
                  <input
                    {...common}
                    ref={setRef}
                    type={id === "client_approval" ? "date" : "text"}
                    inputMode={id === "target_cost" ? "decimal" : undefined}
                    value={drafts[id]}
                    onChange={onChange}
                  />
                )}
                <p id={`${controlId}-hint`} className="text-xs text-muted">
                  {hint(current, id)}
                </p>
                {error ? (
                  <p id={`${controlId}-error`} className="text-s text-bad">
                    {error}
                  </p>
                ) : null}
              </div>
            );
          })}
        </fieldset>
        <div>
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? "Guardando…" : "Guardar paquete"}
          </Button>
        </div>
      </form>
      {notices}
    </div>
  );
}
