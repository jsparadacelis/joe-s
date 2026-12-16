"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type MouseEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import { StatusChip } from "@/components/ui/StatusChip";
import { ApiError } from "@/lib/api";
import {
  ACTION_LABELS,
  ACTION_REASONS,
  EDIT_REASON,
  STATUS_LABELS,
  TRANSITIONS_BY_STATUS,
  lockReason,
  phaseLabel,
  validateDeliverableLink,
  validateDeliverableName,
  type Deliverable,
  type DeliverableAction,
  type DeliverableEdit,
} from "@/lib/deliverables";

export interface DeliverableDetailProps {
  deliverable: Deliverable;
  /** Saves name and link; replaceable in tests. */
  edit: (changes: DeliverableEdit) => Promise<Deliverable>;
  /** Moves the document through its lifecycle; replaceable in tests. */
  transition: (action: DeliverableAction) => Promise<Deliverable>;
  /** Called once per successful change, with the server's answer. */
  onChanged?: (deliverable: Deliverable) => void;
  /** A new value moves the focus (and the view) to the detail: the person opened it from the table. */
  focusKey?: number | null;
}

type FieldId = "name" | "folder_link";
type FocusTarget = FieldId | "status" | "alert" | "confirm" | "issue";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const CONTROL = "w-full rounded-base border bg-surface px-3 py-2 text-m text-ink";
const ISSUE_CONFIRMATION =
  "Una vez emitido no se podrá modificar. El contenido (versión, enlace y autores) queda congelado.";

function formatDate(iso: string): string {
  return iso.slice(0, 10).split("-").reverse().join("/");
}

function serverFieldError(error: ApiError): FieldId | null {
  if (error.code === "invalid_link") return "folder_link";
  if (error.status === 422 && (error.field === "name" || error.field === "folder_link")) return error.field;
  return null;
}

/**
 * Only a single click (or the keyboard, `detail` 0) acts: the second click of a double click would otherwise land on
 * the button that the layout moves under the pointer once the first transition is done.
 */
function isRepeatClick(event: MouseEvent<HTMLButtonElement>): boolean {
  return event.detail > 1;
}

function MetaRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-s font-medium text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-m">{children}</dd>
    </div>
  );
}

/** Detail of a deliverable: its data, its edition (only if the server allows it) and its permitted transitions. */
export function DeliverableDetail({
  deliverable: incoming,
  edit,
  transition,
  onChanged,
  focusKey = null,
}: DeliverableDetailProps) {
  const idPrefix = useId();
  const [current, setCurrent] = useState(incoming);
  const [seen, setSeen] = useState(incoming);
  const [drafts, setDrafts] = useState({ name: incoming.name, folder_link: incoming.folder_link });
  // A new deliverable handed in by the parent replaces the one held here (adjusting state while rendering).
  if (seen !== incoming) {
    setSeen(incoming);
    setCurrent(incoming);
    setDrafts({ name: incoming.name, folder_link: incoming.folder_link });
  }
  const [errors, setErrors] = useState<Partial<Record<FieldId, string>>>({});
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const pending = useRef<FocusTarget | null>(null);
  const nameRef = useRef<HTMLInputElement>(null);
  const linkRef = useRef<HTMLInputElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const issueRef = useRef<HTMLButtonElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focusKey !== null) rootRef.current?.focus();
  }, [focusKey]);

  useEffect(() => {
    const target = pending.current;
    if (!target || busy) return;
    pending.current = null;
    const elements = {
      name: nameRef.current,
      folder_link: linkRef.current,
      status: statusRef.current,
      alert: alertRef.current,
      confirm: confirmRef.current,
      issue: issueRef.current,
    };
    elements[target]?.focus();
  });

  const locked = lockReason(current.status);
  const editable = current.permissions.can_edit && locked === null;
  const available = TRANSITIONS_BY_STATUS[current.status];

  function editDraft(field: FieldId, value: string) {
    setDrafts((previous) => ({ ...previous, [field]: value }));
    setErrors((previous) => {
      if (!(field in previous)) return previous;
      const next = { ...previous };
      delete next[field];
      return next;
    });
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    setStatus(null);
    setAlertText(null);
    const found: Partial<Record<FieldId, string>> = {};
    const nameProblem = validateDeliverableName(drafts.name);
    if (nameProblem) found.name = nameProblem;
    const linkProblem = validateDeliverableLink(drafts.folder_link);
    if (linkProblem) found.folder_link = linkProblem;
    const firstInvalid = (Object.keys(found) as FieldId[])[0];
    setErrors(found);
    if (firstInvalid) {
      pending.current = firstInvalid;
      return;
    }
    const changes: DeliverableEdit = {};
    if (drafts.name.trim() !== current.name) changes.name = drafts.name.trim();
    if (drafts.folder_link.trim() !== current.folder_link) changes.folder_link = drafts.folder_link.trim();
    if (Object.keys(changes).length === 0) {
      setStatus("No hay cambios que guardar");
      return;
    }
    submitting.current = true;
    setBusy(true);
    try {
      const saved = await edit(changes);
      setCurrent(saved);
      setDrafts({ name: saved.name, folder_link: saved.folder_link });
      setStatus("Cambios guardados");
      pending.current = "status";
      onChanged?.(saved);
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

  async function move(action: DeliverableAction) {
    if (submitting.current) return;
    submitting.current = true;
    setStatus(null);
    setAlertText(null);
    setBusy(true);
    try {
      const saved = await transition(action);
      setCurrent(saved);
      setDrafts({ name: saved.name, folder_link: saved.folder_link });
      setStatus("Entregable actualizado");
      setConfirming(false);
      pending.current = "status";
      onChanged?.(saved);
    } catch (caught) {
      setAlertText(caught instanceof ApiError ? caught.message : UNEXPECTED_MESSAGE);
      pending.current = "alert";
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function choose(action: DeliverableAction) {
    if (action === "issue") {
      setAlertText(null);
      setConfirming(true);
      pending.current = "confirm";
      return;
    }
    void move(action);
  }

  function cancelIssue() {
    setConfirming(false);
    setAlertText(null);
    pending.current = "issue";
  }

  const notices = (
    <>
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
    </>
  );

  const readonly = (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      <MetaRow label="Nombre">{current.name}</MetaRow>
      <MetaRow label="Enlace a la carpeta oficial">
        <a
          href={current.folder_link}
          target="_blank"
          rel="noopener noreferrer"
          className="break-all font-medium text-ink underline decoration-hair underline-offset-2 hover:decoration-ink"
        >
          {current.folder_link}
        </a>
      </MetaRow>
    </dl>
  );

  const edition = (
    <form aria-label="Editar entregable" noValidate onSubmit={(event) => void save(event)} className="flex flex-col gap-3">
      <fieldset disabled={busy} className="grid gap-3 border-0 p-0 sm:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-1.5">
          <label htmlFor={`${idPrefix}-name`} className="text-s font-medium">
            Nombre
          </label>
          <input
            id={`${idPrefix}-name`}
            ref={nameRef}
            type="text"
            aria-required
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? `${idPrefix}-name-error` : undefined}
            className={`${CONTROL} ${errors.name ? "border-bad" : "border-hair"}`}
            value={drafts.name}
            onChange={(event) => editDraft("name", event.target.value)}
          />
          {errors.name ? (
            <p id={`${idPrefix}-name-error`} className="text-s text-bad">
              {errors.name}
            </p>
          ) : null}
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <label htmlFor={`${idPrefix}-folder_link`} className="text-s font-medium">
            Enlace a la carpeta oficial
          </label>
          <input
            id={`${idPrefix}-folder_link`}
            ref={linkRef}
            type="text"
            inputMode="url"
            aria-required
            aria-invalid={errors.folder_link ? true : undefined}
            aria-describedby={errors.folder_link ? `${idPrefix}-folder_link-error` : undefined}
            className={`${CONTROL} ${errors.folder_link ? "border-bad" : "border-hair"}`}
            value={drafts.folder_link}
            onChange={(event) => editDraft("folder_link", event.target.value)}
          />
          {errors.folder_link ? (
            <p id={`${idPrefix}-folder_link-error`} className="text-s text-bad">
              {errors.folder_link}
            </p>
          ) : null}
        </div>
      </fieldset>
      <div>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Guardando…" : "Guardar cambios"}
        </Button>
      </div>
    </form>
  );

  return (
    <div ref={rootRef} role="region" aria-label="Detalle del entregable" tabIndex={-1} className="min-w-0 rounded-base">
      <Panel title={`Entregable: ${current.name}`} description={`v${current.version} · ${STATUS_LABELS[current.status]}`}>
        <div className="flex flex-col gap-4">
          {locked ? <Notice tone="warn">{locked}</Notice> : null}
          {!editable && locked === null ? <Notice tone="info">{EDIT_REASON}</Notice> : null}
          {notices}
          {editable ? edition : readonly}
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetaRow label="Fase">{phaseLabel(current.phase)}</MetaRow>
            <MetaRow label="Estado">
              <StatusChip tone={current.status === "issued" ? "point" : current.status === "archived" ? "off" : "neutral"}>
                {STATUS_LABELS[current.status]}
              </StatusChip>
            </MetaRow>
            <MetaRow label="Versión">{`v${current.version}`}</MetaRow>
            <MetaRow label="Autor">{current.author}</MetaRow>
            <MetaRow label="Revisor">{current.reviewer ?? "—"}</MetaRow>
            <MetaRow label="Aprobador">{current.approver ?? "—"}</MetaRow>
            <MetaRow label="Firmante">{current.signatory ?? "—"}</MetaRow>
            <MetaRow label="Fecha de emisión">{current.issued_at === null ? "—" : formatDate(current.issued_at)}</MetaRow>
          </dl>
          {available.length > 0 ? (
            <div role="group" aria-label="Acciones del entregable" className="flex flex-col gap-2">
              <p className="text-s font-semibold">Acciones</p>
              <div className="flex flex-wrap items-start gap-3">
                {available.map((action) => {
                  const enabled = current.permissions.actions.includes(action);
                  const reason = enabled ? null : ACTION_REASONS[action];
                  const reasonId = `${idPrefix}-${action}-reason`;
                  return (
                    <div key={action} className="flex max-w-64 flex-col gap-1">
                      <Button
                        ref={action === "issue" ? issueRef : undefined}
                        disabled={!enabled || busy}
                        aria-describedby={reason ? reasonId : undefined}
                        onClick={(event) => {
                          if (!isRepeatClick(event)) choose(action);
                        }}
                      >
                        {ACTION_LABELS[action]}
                      </Button>
                      {reason ? (
                        <p id={reasonId} className="text-xs text-muted">
                          {reason}
                        </p>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}
          {confirming ? (
            <div
              role="group"
              aria-label="Confirmar emisión"
              onKeyDown={(event) => {
                if (event.key === "Escape" && !busy) cancelIssue();
              }}
              className="flex flex-col gap-3 rounded-base bg-surface-2 p-3.5"
            >
              <p className="text-s">{ISSUE_CONFIRMATION}</p>
              <div className="flex gap-3">
                <Button
                  ref={confirmRef}
                  variant="primary"
                  disabled={busy}
                  onClick={(event) => {
                    if (!isRepeatClick(event)) void move("issue");
                  }}
                >
                  {busy ? "Emitiendo…" : "Confirmar emisión"}
                </Button>
                <Button disabled={busy} onClick={cancelIssue}>
                  Cancelar
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      </Panel>
    </div>
  );
}
