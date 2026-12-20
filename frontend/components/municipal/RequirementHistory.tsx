import { DeliverableLink } from "@/components/municipal/DeliverableLink";
import { StatusChip } from "@/components/ui/StatusChip";
import type { Deliverable } from "@/lib/deliverables";
import { REQUIREMENT_STATUS_LABELS, formatDate, type Requirement } from "@/lib/municipal";

export type RequirementHistoryProps = {
  code: string;
  requirements: readonly Requirement[];
  deliverables: readonly Deliverable[];
};

/** Every requirement of the procedure, corrected ones included, with the issued version and its correction. */
export function RequirementHistory({ code, requirements, deliverables }: RequirementHistoryProps) {
  if (requirements.length === 0) return <p className="text-s text-muted">Aún no hay requerimientos.</p>;
  return (
    <ol aria-label="Historial de requerimientos" className="flex flex-col gap-3">
      {requirements.map((requirement, index) => (
        <li key={requirement.id} className="flex min-w-0 flex-col gap-1.5 rounded-base border border-hair p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-s font-semibold">Requerimiento {index + 1}</span>
            <StatusChip tone={requirement.status === "open" ? "warn" : "ok"}>{REQUIREMENT_STATUS_LABELS[requirement.status]}</StatusChip>
          </div>
          <p className="wrap-anywhere text-m">{requirement.description}</p>
          <p className="text-s text-muted">
            Recibido el {formatDate(requirement.received_on)} · Plazo hasta el {formatDate(requirement.due_on)}
            {requirement.completed_on ? ` · Subsanado el ${formatDate(requirement.completed_on)}` : ""}
          </p>
          <div className="flex flex-col gap-1 sm:flex-row sm:flex-wrap sm:gap-x-4">
            <DeliverableLink
              code={code}
              label="Versión emitida"
              deliverableId={requirement.issued_deliverable_id}
              version={requirement.issued_version}
              deliverables={deliverables}
            />
            <DeliverableLink
              code={code}
              label="Corrección"
              deliverableId={requirement.correction_deliverable_id}
              version={requirement.correction_version}
              deliverables={deliverables}
            />
          </div>
        </li>
      ))}
    </ol>
  );
}
