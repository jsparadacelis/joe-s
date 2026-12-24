"use client";

import { useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import type { Member } from "@/lib/members";
import { type TaskInput, type TasksApi, validateTaskTitle } from "@/lib/tasks";
import { Field, ignoreRepeatSubmit, placeError, type PlacedError } from "./fields";
import type { WriteAndReload } from "./TaskCard";

export type NewTaskFormProps = {
  code: string;
  members: Member[];
  api: TasksApi;
  onWrite: WriteAndReload;
};

/** «Nueva tarea» (RGB-40): title and optional active assignee; the server still validates and decides permissions. */
export function NewTaskForm({ code, members, api, onWrite }: NewTaskFormProps) {
  const [title, setTitle] = useState("");
  const [assignee, setAssignee] = useState("");
  const [fieldError, setFieldError] = useState<PlacedError | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const choosable = members.filter((member) => member.status !== "revoked");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busyRef.current) return;
    const problem = validateTaskTitle(title);
    if (problem) {
      setFieldError({ field: "title", message: problem });
      setFormError(null);
      return;
    }
    const input: TaskInput = { title: title.trim() };
    if (assignee !== "") input.assignee_id = assignee;
    busyRef.current = true;
    setBusy(true);
    setFieldError(null);
    setFormError(null);
    try {
      const created = await api.create(code, input);
      await onWrite(async () => created, "Tarea creada", created.id);
      setTitle("");
      setAssignee("");
    } catch (caught) {
      const placed = placeError(caught, ["title", "assignee_id"]);
      if (placed.field === "title" || placed.field === "assignee_id") {
        setFieldError({ field: placed.field, message: placed.message });
      } else {
        setFormError(placed.message);
      }
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  return (
    <form aria-label="Nueva tarea" onSubmit={submit} noValidate className="flex min-w-0 flex-col gap-3">
      <Field
        id="new-task-title"
        label="Título"
        error={fieldError?.field === "title" ? fieldError.message : undefined}
      >
        {(control) => (
          <input
            {...control}
            type="text"
            autoComplete="off"
            value={title}
            onChange={(event) => {
              setTitle(event.target.value);
              if (fieldError?.field === "title") setFieldError(null);
            }}
          />
        )}
      </Field>
      <Field
        id="new-task-assignee"
        label="Responsable"
        error={fieldError?.field === "assignee_id" ? fieldError.message : undefined}
      >
        {(control) => (
          <select
            {...control}
            value={assignee}
            onChange={(event) => {
              setAssignee(event.target.value);
              if (fieldError?.field === "assignee_id") setFieldError(null);
            }}
          >
            <option value="">Sin responsable</option>
            {choosable.map((member) => (
              <option key={member.id} value={member.id}>
                {member.email}
              </option>
            ))}
          </select>
        )}
      </Field>
      {formError ? <Notice tone="bad">{formError}</Notice> : null}
      <div className="flex min-w-0 flex-wrap gap-2">
        <Button type="submit" size="sm" variant="primary" disabled={busy} onClick={ignoreRepeatSubmit}>
          Crear tarea
        </Button>
      </div>
    </form>
  );
}
