"use client";

import { useRef, useState, type FormEvent } from "react";
import { Field, ignoreRepeatSubmit, placeError } from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import type { Deliverable } from "@/lib/deliverables";
import {
  splitLines,
  validateDueOn,
  validateReceivedOn,
  validateRequirementDescription,
  validateTaskLines,
  type RequirementInput,
} from "@/lib/municipal";

type FieldId = "description" | "received_on" | "due_on" | "tasks" | "deliverable_id";
const FIELD_IDS: readonly FieldId[] = ["description", "received_on", "due_on", "tasks", "deliverable_id"];

export type RequirementFormProps = {
  today: string;
  /** The issued deliverables of the project; the correction opens version n+1 of the chosen one. */
  issued: readonly Deliverable[];
  onSubmit: (input: RequirementInput) => Promise<void>;
};

/** «Registrar requerimiento» (RGB-37): what the authority asks for, its deadline and the tasks to correct it. */
export function RequirementForm({ today, issued, onSubmit }: RequirementFormProps) {
  const [drafts, setDrafts] = useState<Record<FieldId, string>>({
    description: "",
    received_on: today,
    due_on: "",
    tasks: "",
    deliverable_id: "",
  });
  const [errors, setErrors] = useState<Partial<Record<FieldId, string>>>({});
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const controls = useRef<Partial<Record<FieldId, HTMLElement | null>>>({});
  const id = (field: FieldId) => `municipal-requirement-${field}`;
  const set = (field: FieldId) => (e: { target: { value: string } }) => setDrafts((d) => ({ ...d, [field]: e.target.value }));
  const bind = (field: FieldId) => (element: HTMLElement | null) => {
    controls.current[field] = element;
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    setAlert(null);
    const found: Partial<Record<FieldId, string>> = {};
    const problems: [FieldId, string | null][] = [
      ["description", validateRequirementDescription(drafts.description)],
      ["received_on", validateReceivedOn(drafts.received_on)],
      ["due_on", validateDueOn(drafts.due_on, drafts.received_on)],
      ["tasks", validateTaskLines(drafts.tasks)],
    ];
    for (const [field, problem] of problems) if (problem) found[field] = problem;
    setErrors(found);
    const first = FIELD_IDS.find((field) => found[field]);
    if (first) {
      controls.current[first]?.focus();
      return;
    }
    const input: RequirementInput = {
      description: drafts.description.trim(),
      received_on: drafts.received_on.trim(),
      due_on: drafts.due_on.trim(),
      tasks: splitLines(drafts.tasks),
    };
    if (drafts.deliverable_id !== "") input.deliverable_id = drafts.deliverable_id;
    setPending(true);
    try {
      await onSubmit(input);
    } catch (caught) {
      const placed = placeError(caught, FIELD_IDS);
      if (placed.field) {
        setErrors({ [placed.field]: placed.message });
        controls.current[placed.field as FieldId]?.focus();
      } else setAlert(placed.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label="Registrar requerimiento" noValidate onSubmit={submit} className="grid min-w-0 gap-3 sm:grid-cols-2">
      <Field id={id("description")} label="Descripción" error={errors.description} className="sm:col-span-2">
        {(control) => (
          <textarea {...control} ref={bind("description")} rows={3} aria-required value={drafts.description} onChange={set("description")} />
        )}
      </Field>
      <Field id={id("received_on")} label="Fecha de recepción" error={errors.received_on}>
        {(control) => (
          <input {...control} ref={bind("received_on")} type="date" aria-required value={drafts.received_on} onChange={set("received_on")} />
        )}
      </Field>
      <Field id={id("due_on")} label="Plazo de subsanación" error={errors.due_on}>
        {(control) => <input {...control} ref={bind("due_on")} type="date" aria-required value={drafts.due_on} onChange={set("due_on")} />}
      </Field>
      <Field id={id("tasks")} label="Tareas (una por línea)" error={errors.tasks} className="sm:col-span-2">
        {(control) => <textarea {...control} ref={bind("tasks")} rows={4} aria-required value={drafts.tasks} onChange={set("tasks")} />}
      </Field>
      <Field id={id("deliverable_id")} label="Entregable emitido" error={errors.deliverable_id} className="sm:col-span-2">
        {(control) => (
          <select {...control} ref={bind("deliverable_id")} value={drafts.deliverable_id} onChange={set("deliverable_id")}>
            <option value="">El último emitido</option>
            {issued.map((d) => (
              <option key={d.id} value={d.id}>
                {`${d.name} · v${d.version}`}
              </option>
            ))}
          </select>
        )}
      </Field>
      <p className="text-s text-muted sm:col-span-2">
        Se abre la versión siguiente del entregable para corregirlo; la versión emitida no cambia.
      </p>
      {alert ? (
        <div className="sm:col-span-2">
          <Notice tone="bad">{alert}</Notice>
        </div>
      ) : null}
      <div className="sm:col-span-2">
        <Button type="submit" variant="primary" disabled={pending} onClick={ignoreRepeatSubmit}>
          Registrar requerimiento
        </Button>
      </div>
    </form>
  );
}
