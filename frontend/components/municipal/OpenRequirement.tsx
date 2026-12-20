"use client";

import { useState } from "react";
import { DeliverableLink } from "@/components/municipal/DeliverableLink";
import { ExpectedResumptionForm } from "@/components/municipal/ExpectedResumptionForm";
import { placeError } from "@/components/risks/fields";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import type { Deliverable } from "@/lib/deliverables";
import { correctReason, deadlineLabel, formatDate, type MunicipalProcedure, type Requirement } from "@/lib/municipal";

export type OpenRequirementProps = {
  code: string;
  procedure: MunicipalProcedure;
  requirement: Requirement;
  deliverables: readonly Deliverable[];
  today: string;
  /** Id of the visible text that explains why the person cannot change the tasks. */
  readOnlyReasonId?: string;
  toggleTask: (taskId: string, done: boolean) => Promise<void>;
  correct: (expectedResumption: string) => Promise<void>;
};

/** The requirement waiting for its correction (RGB-37): deadline, tasks and «Presentar subsanación». */
export function OpenRequirement({
  code,
  procedure,
  requirement,
  deliverables,
  today,
  readOnlyReasonId,
  toggleTask,
  correct,
}: OpenRequirementProps) {
  const [busyTask, setBusyTask] = useState<string | null>(null);
  const [alert, setAlert] = useState<string | null>(null);
  const canToggle = procedure.permissions.actions.includes("toggle_task");
  const canCorrect = procedure.permissions.actions.includes("correct");

  async function toggle(taskId: string, done: boolean) {
    if (busyTask !== null) return;
    setAlert(null);
    setBusyTask(taskId);
    try {
      await toggleTask(taskId, done);
    } catch (caught) {
      setAlert(placeError(caught, []).message);
    } finally {
      setBusyTask(null);
    }
  }

  return (
    <Panel
      title="Requerimiento abierto"
      titleId="municipal-open-requirement"
      description="Marca cada tarea al terminarla; la subsanación se presenta con todas hechas."
    >
      <p className="wrap-anywhere text-m">{requirement.description}</p>
      <div className="flex flex-col gap-1 text-s text-muted">
        <p>Recibido el {formatDate(requirement.received_on)}</p>
        <p>
          Plazo hasta el {formatDate(requirement.due_on)} · {deadlineLabel(requirement.due_on, today)}
        </p>
        <DeliverableLink
          code={code}
          label="Se corrige en"
          deliverableId={requirement.correction_deliverable_id}
          version={requirement.correction_version}
          deliverables={deliverables}
        />
      </div>
      <fieldset className="flex min-w-0 flex-col gap-2">
        <legend className="mb-1 text-s font-medium">Tareas</legend>
        <ul className="flex flex-col gap-2">
          {requirement.tasks.map((task) => (
            <li key={task.id}>
              <label className="flex min-w-0 items-start gap-2 text-m">
                <input
                  type="checkbox"
                  className="mt-1 size-4 flex-none accent-point"
                  checked={task.done}
                  // Not disabled while a change is being sent (the focus would be lost): a second change waits.
                  disabled={!canToggle}
                  aria-describedby={!canToggle ? readOnlyReasonId : undefined}
                  onChange={(e) => toggle(task.id, e.target.checked)}
                />
                <span className="wrap-anywhere">{task.description}</span>
              </label>
            </li>
          ))}
        </ul>
      </fieldset>
      {alert ? <Notice tone="bad">{alert}</Notice> : null}
      {canCorrect ? (
        <ExpectedResumptionForm
          name="Presentar subsanación"
          idPrefix="municipal-correct"
          today={today}
          submitLabel="Subsanar"
          disabledReason={correctReason(procedure, requirement)}
          onSubmit={correct}
        />
      ) : null}
    </Panel>
  );
}
