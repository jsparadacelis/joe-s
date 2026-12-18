import { StatusChip, type StatusTone } from "@/components/ui/StatusChip";
import { Table, type TableColumn } from "@/components/ui/Table";
import { STATUS_LABELS, type ChangeRequest, type ChangeStatus } from "@/lib/change-requests";

export interface ChangeRequestTableProps {
  changeRequests: ChangeRequest[];
  /** Id of the change whose detail is open, if any. */
  selectedId: string | null;
  onOpen: (change: ChangeRequest) => void;
}

/** Tone of each state; the chip always carries the state in words. */
export const STATUS_TONES: Record<ChangeStatus, StatusTone> = {
  proposed: "neutral",
  analyzed: "warn",
  approved: "ok",
  rejected: "bad",
  implemented: "point",
};

/** The change register of the project (RGB-38): one row per change, the description opens its detail. */
export function ChangeRequestTable({ changeRequests, selectedId, onOpen }: ChangeRequestTableProps) {
  const columns: TableColumn<ChangeRequest>[] = [
    {
      key: "description",
      header: "Descripción",
      render: (change) => (
        <button
          type="button"
          aria-current={change.id === selectedId ? "true" : undefined}
          data-change-id={change.id}
          onClick={() => onOpen(change)}
          className="min-w-48 text-left font-medium text-ink underline decoration-hair underline-offset-4 wrap-anywhere hover:decoration-ink focus-visible:outline-2 focus-visible:outline-point aria-[current=true]:decoration-point"
        >
          {change.description}
        </button>
      ),
    },
    { key: "origin", header: "Origen", render: (change) => <span className="block min-w-40 wrap-anywhere text-ink-2">{change.origin}</span> },
    {
      key: "status",
      header: "Estado",
      render: (change) => <StatusChip tone={STATUS_TONES[change.status]}>{STATUS_LABELS[change.status]}</StatusChip>,
    },
    { key: "version", header: "Versión", align: "end", render: (change) => `v${change.version}` },
  ];
  return (
    <div className="overflow-x-auto">
      <Table
        caption="Cambios del proyecto"
        columns={columns}
        rows={changeRequests}
        getRowKey={(change) => change.id}
        emptyMessage="Aún no hay cambios registrados."
      />
    </div>
  );
}
