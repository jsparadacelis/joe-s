"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Field, ignoreRepeatSubmit, isRepeatClick, placeError } from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { StatusChip } from "@/components/ui/StatusChip";
import { Table, type TableColumn } from "@/components/ui/Table";
import {
  formatDate,
  supersedeReason,
  validateDecidedBy,
  validateDecidedOn,
  validateDecisionSummary,
  type Decision,
  type DecisionInput,
} from "@/lib/risks";

type DecisionField = "summary" | "decided_by" | "decided_on";
const FIELDS: readonly DecisionField[] = ["summary", "decided_by", "decided_on"];

export type DecisionsRegisterProps = {
  decisions: readonly Decision[];
  today: string;
  record: (input: DecisionInput) => Promise<Decision>;
  onRecorded: (decision: Decision) => void;
};

/**
 * «Decisiones del proyecto»: an insert-only register. A decision is never edited nor deleted; it is superseded by
 * recording another one, and the chain of substitutions is shown on both ends.
 */
export function DecisionsRegister({ decisions, today, record, onRecorded }: DecisionsRegisterProps) {
  const idPrefix = useId();
  const [superseding, setSuperseding] = useState<Decision | null>(null);
  // Cancelling a substitution gives the focus back to the «Sustituir» it came from.
  const returnFocusTo = useRef<string | null>(null);
  const supersedeId = (decisionId: string) => `${idPrefix}-supersede-${decisionId}`;
  useEffect(() => {
    if (!returnFocusTo.current) return;
    document.getElementById(supersedeId(returnFocusTo.current))?.focus();
    returnFocusTo.current = null;
  });
  const [status, setStatus] = useState<string | null>(null);
  // Each recorded decision starts a blank form.
  const [round, setRound] = useState(0);
  const summaryOf = (id: string | null) => decisions.find((d) => d.id === id)?.summary ?? id ?? "";

  const columns: TableColumn<Decision>[] = [
    {
      key: "summary",
      header: "Qué se decidió",
      render: (d) => (
        <div className="flex min-w-48 flex-col gap-1">
          <span className="font-medium wrap-anywhere">{d.summary}</span>
          {d.supersedes ? <span className="text-s text-muted wrap-anywhere">{`Sustituye a «${summaryOf(d.supersedes)}»`}</span> : null}
          {d.superseded_by ? (
            <span className="text-s text-muted wrap-anywhere">{`Sustituida por «${summaryOf(d.superseded_by)}»`}</span>
          ) : null}
        </div>
      ),
    },
    { key: "who", header: "Quién", render: (d) => <span className="block min-w-32 wrap-anywhere">{d.decided_by}</span> },
    { key: "when", header: "Cuándo", render: (d) => formatDate(d.decided_on) },
    {
      key: "status",
      header: "Estado",
      render: (d) => <StatusChip tone={d.superseded_by ? "off" : "ok"}>{d.superseded_by ? "Sustituida" : "Vigente"}</StatusChip>,
    },
    {
      key: "supersede",
      header: "Sustitución",
      render: (d) => {
        const why = supersedeReason(d);
        const reasonId = `${idPrefix}-why-${d.id}`;
        return (
          <div className="flex min-w-40 flex-col items-start gap-1">
            <Button
              id={supersedeId(d.id)}
              size="sm"
              disabled={why !== null}
              aria-describedby={why ? reasonId : undefined}
              onClick={(event) => {
                if (isRepeatClick(event)) return;
                setStatus(null);
                setSuperseding(d);
              }}
            >
              Sustituir
            </Button>
            {why ? (
              <span id={reasonId} className="text-xs text-muted">
                {why}
              </span>
            ) : null}
          </div>
        );
      },
    },
  ];

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <p className="text-s text-muted">
        Las decisiones no se editan ni se borran: para cambiar una, registra otra que la sustituya y queda la cadena.
      </p>
      <div className="min-w-0 overflow-x-auto">
        <Table
          caption="Decisiones del proyecto"
          columns={columns}
          rows={decisions}
          getRowKey={(d) => d.id}
          emptyMessage="Aún no hay decisiones registradas."
        />
      </div>
      <DecisionForm
        key={`${superseding?.id ?? "new"}-${round}`}
        today={today}
        superseding={superseding}
        record={record}
        onCancel={() => {
          returnFocusTo.current = superseding?.id ?? null;
          setSuperseding(null);
        }}
        onRecorded={(decision) => {
          setSuperseding(null);
          setRound((n) => n + 1);
          setStatus("Decisión registrada");
          onRecorded(decision);
        }}
      />
      {status ? <Notice tone="ok">{status}</Notice> : null}
    </div>
  );
}

type DecisionFormProps = {
  today: string;
  superseding: Decision | null;
  record: (input: DecisionInput) => Promise<Decision>;
  onCancel: () => void;
  onRecorded: (decision: Decision) => void;
};

/** «Nueva decisión» or, superseding one, «Sustituir decisión». */
function DecisionForm({ today, superseding, record, onCancel, onRecorded }: DecisionFormProps) {
  const idPrefix = useId();
  const [drafts, setDrafts] = useState<Record<DecisionField, string>>({ summary: "", decided_by: "", decided_on: today });
  const [errors, setErrors] = useState<Partial<Record<DecisionField, string>>>({});
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const controls = useRef<Partial<Record<DecisionField, HTMLElement | null>>>({});
  const focusAfter = useRef<DecisionField | null>(superseding ? "summary" : null);
  useEffect(() => {
    if (busy || !focusAfter.current) return;
    controls.current[focusAfter.current]?.focus();
    focusAfter.current = null;
  });

  function change(id: DecisionField, value: string) {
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
    setAlertText(null);
    const found: Partial<Record<DecisionField, string>> = {};
    const problems: Record<DecisionField, string | null> = {
      summary: validateDecisionSummary(drafts.summary),
      decided_by: validateDecidedBy(drafts.decided_by),
      decided_on: validateDecidedOn(drafts.decided_on, today),
    };
    for (const id of FIELDS) if (problems[id]) found[id] = problems[id]!;
    setErrors(found);
    const firstInvalid = FIELDS.find((id) => found[id]);
    if (firstInvalid) {
      controls.current[firstInvalid]?.focus();
      return;
    }
    const input: DecisionInput = {
      summary: drafts.summary.trim(),
      decided_by: drafts.decided_by.trim(),
      decided_on: drafts.decided_on.trim(),
    };
    if (superseding) input.supersedes = superseding.id;
    pending.current = true;
    setBusy(true);
    try {
      onRecorded(await record(input));
    } catch (caught) {
      const placed = placeError(caught, FIELDS);
      if (placed.field) {
        setErrors({ [placed.field]: placed.message });
        focusAfter.current = placed.field as DecisionField;
      } else setAlertText(placed.message);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  const id = (field: DecisionField) => `${idPrefix}-${field}`;
  const setRef = (field: DecisionField) => (element: HTMLElement | null) => void (controls.current[field] = element);
  return (
    <form
      aria-label={superseding ? "Sustituir decisión" : "Nueva decisión"}
      noValidate
      onSubmit={(e) => void submit(e)}
      className="flex min-w-0 flex-col gap-3 border-t border-hair pt-4"
    >
      <h3 className="text-m font-semibold">{superseding ? "Sustituir decisión" : "Nueva decisión"}</h3>
      {superseding ? <p className="text-s wrap-anywhere">{`Sustituye a «${superseding.summary}»`}</p> : null}
      <fieldset disabled={busy} className="grid min-w-0 gap-3 border-0 p-0 sm:grid-cols-2">
        <Field id={id("summary")} label="Qué se decidió" error={errors.summary} className="sm:col-span-2">
          {(control) => (
            <textarea
              {...control}
              ref={setRef("summary")}
              rows={2}
              aria-required
              value={drafts.summary}
              onChange={(e) => change("summary", e.target.value)}
            />
          )}
        </Field>
        <Field id={id("decided_by")} label="Quién decidió" error={errors.decided_by} hint="Persona u órgano: el cliente, la dirección…">
          {(control) => (
            <input
              {...control}
              ref={setRef("decided_by")}
              type="text"
              aria-required
              value={drafts.decided_by}
              onChange={(e) => change("decided_by", e.target.value)}
            />
          )}
        </Field>
        <Field id={id("decided_on")} label="Fecha de la decisión" error={errors.decided_on}>
          {(control) => (
            <input
              {...control}
              ref={setRef("decided_on")}
              type="date"
              max={today}
              aria-required
              value={drafts.decided_on}
              onChange={(e) => change("decided_on", e.target.value)}
            />
          )}
        </Field>
      </fieldset>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={busy} onClick={ignoreRepeatSubmit}>
          {busy ? "Registrando…" : "Registrar decisión"}
        </Button>
        {superseding ? <Button onClick={onCancel}>Cancelar sustitución</Button> : null}
      </div>
      {alertText ? <Notice tone="bad">{alertText}</Notice> : null}
    </form>
  );
}
