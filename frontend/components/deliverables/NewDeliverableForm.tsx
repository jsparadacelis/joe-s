"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import {
  phaseLabel,
  validateDeliverableLink,
  validateDeliverableName,
  type Deliverable,
  type DeliverableCreate,
} from "@/lib/deliverables";

export interface NewDeliverableFormProps {
  /** The project's current phase; the server assigns it to the new deliverable. */
  currentPhase: number;
  /** Creates the document; replaceable in tests. */
  create: (input: DeliverableCreate) => Promise<Deliverable>;
  /** Called with the created document, once per successful creation. */
  onCreated?: (deliverable: Deliverable) => void;
}

type FieldId = "name" | "folder_link";
type FocusTarget = FieldId | "status" | "alert";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";

function serverFieldError(error: ApiError): FieldId | null {
  if (error.code === "invalid_link") return "folder_link";
  if (error.status === 422 && (error.field === "name" || error.field === "folder_link")) return error.field;
  return null;
}

/** Creates a deliverable with its name and official folder link; the phase is the project's current one. */
export function NewDeliverableForm({ currentPhase, create, onCreated }: NewDeliverableFormProps) {
  const idPrefix = useId();
  const [name, setName] = useState("");
  const [link, setLink] = useState("");
  const [errors, setErrors] = useState<Partial<Record<FieldId, string>>>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pending = useRef<FocusTarget | null>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const linkRef = useRef<HTMLInputElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);

  // Focus moves once the controls are enabled again (a disabled control cannot take it).
  useEffect(() => {
    const target = pending.current;
    if (!target || busy) return;
    pending.current = null;
    const elements = { name: nameRef.current, folder_link: linkRef.current, status: statusRef.current, alert: alertRef.current };
    elements[target]?.focus();
  });

  function edit(field: FieldId, value: string) {
    if (field === "name") setName(value);
    else setLink(value);
    setErrors((previous) => {
      if (!(field in previous)) return previous;
      const next = { ...previous };
      delete next[field];
      return next;
    });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    setAlertText(null);
    setStatus(null);
    const found: Partial<Record<FieldId, string>> = {};
    const nameProblem = validateDeliverableName(name);
    if (nameProblem) found.name = nameProblem;
    const linkProblem = validateDeliverableLink(link);
    if (linkProblem) found.folder_link = linkProblem;
    const firstInvalid = (Object.keys(found) as FieldId[])[0];
    setErrors(found);
    if (firstInvalid) {
      pending.current = firstInvalid;
      return;
    }
    submitting.current = true;
    setBusy(true);
    try {
      const created = await create({ name: name.trim(), folder_link: link.trim() });
      setName("");
      setLink("");
      setStatus("Entregable creado");
      pending.current = "status";
      onCreated?.(created);
    } catch (caught) {
      const field = caught instanceof ApiError ? serverFieldError(caught) : null;
      if (caught instanceof ApiError && field) {
        setErrors({ [field]: caught.message });
        pending.current = field;
      } else {
        setAlertText(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
        pending.current = "alert";
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const field = (id: FieldId) => {
    const controlId = `${idPrefix}-${id}`;
    const error = errors[id];
    return {
      id: controlId,
      "aria-required": true,
      "aria-invalid": error ? true : undefined,
      "aria-describedby": error ? `${controlId}-hint ${controlId}-error` : `${controlId}-hint`,
      className: `${CONTROL} ${error ? "border-bad" : "border-hair"}`,
    } as const;
  };

  return (
    <section className="flex min-w-0 flex-col gap-3.5 rounded-base border border-hair bg-surface p-[18px]">
      <div className="flex flex-col gap-1">
        <h2 className="text-l font-semibold">Nuevo entregable</h2>
        <p className="text-s text-muted">Solo se guarda el enlace a la carpeta oficial; no se suben archivos.</p>
      </div>
      <form aria-label="Nuevo entregable" noValidate onSubmit={(event) => void submit(event)} className="flex flex-col gap-3">
        <fieldset disabled={busy} className="grid gap-3 border-0 p-0 sm:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-1.5">
            <label htmlFor={`${idPrefix}-name`} className="text-s font-medium">
              Nombre
            </label>
            <input
              {...field("name")}
              ref={nameRef}
              type="text"
              value={name}
              onChange={(event) => edit("name", event.target.value)}
            />
            <p id={`${idPrefix}-name-hint`} className="text-xs text-muted">
              Obligatorio: hasta 300 caracteres.
            </p>
            {errors.name ? (
              <p id={`${idPrefix}-name-error`} className="text-s text-bad">
                {errors.name}
              </p>
            ) : null}
          </div>
          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-s font-medium">Fase</span>
            <p className="rounded-base bg-surface-2 px-3 py-2 text-m">{phaseLabel(currentPhase)}</p>
            <p className="text-xs text-muted">La asigna el servidor: es la fase actual del proyecto.</p>
          </div>
          <div className="flex min-w-0 flex-col gap-1.5 sm:col-span-2">
            <label htmlFor={`${idPrefix}-folder_link`} className="text-s font-medium">
              Enlace a la carpeta oficial
            </label>
            <input
              {...field("folder_link")}
              ref={linkRef}
              type="text"
              inputMode="url"
              value={link}
              onChange={(event) => edit("folder_link", event.target.value)}
            />
            <p id={`${idPrefix}-folder_link-hint`} className="text-xs text-muted">
              Obligatorio: enlace http o https a la carpeta oficial.
            </p>
            {errors.folder_link ? (
              <p id={`${idPrefix}-folder_link-error`} className="text-s text-bad">
                {errors.folder_link}
              </p>
            ) : null}
          </div>
        </fieldset>
        <div className="flex flex-col gap-3">
          <div>
            <Button type="submit" variant="primary" disabled={busy}>
              {busy ? "Creando…" : "Crear entregable"}
            </Button>
          </div>
          {status ? (
            <Notice ref={statusRef} tone="ok" tabIndex={-1}>
              {status}
            </Notice>
          ) : null}
          {alertText ? (
            <Notice ref={alertRef} tone="bad" tabIndex={-1}>
              {alertText}
            </Notice>
          ) : null}
        </div>
      </form>
    </section>
  );
}
