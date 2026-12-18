import Link from "next/link";
import { EmptyState } from "@/components/layout/EmptyState";
import { Table, type TableColumn } from "@/components/ui/Table";
import { delayText, type Notice } from "@/lib/notices";
import { REASON_LABEL, formatDate } from "@/lib/timing";

export type NoticesTableProps = {
  notices: readonly Notice[];
};

const COLUMNS: readonly TableColumn<Notice>[] = [
  {
    key: "project",
    header: "Proyecto",
    render: (notice) => (
      <Link
        href={`/projects/${encodeURIComponent(notice.projectCode)}/plan-and-timing`}
        className="flex flex-col rounded-base focus-visible:outline-2 focus-visible:outline-point"
      >
        <span className="text-xs text-muted tabular-nums">{notice.projectCode}</span>
        <span className="break-words font-medium text-ink">{notice.projectName}</span>
      </Link>
    ),
  },
  { key: "reason", header: "Motivo", render: (notice) => REASON_LABEL[notice.reason] },
  {
    key: "expected",
    header: "Reanudación prevista",
    render: (notice) => <span className="tabular-nums">{formatDate(notice.expectedResumption)}</span>,
  },
  {
    key: "delay",
    header: "Retraso",
    render: (notice) => <span className="font-medium text-bad tabular-nums">{delayText(notice.daysOverdue)}</span>,
  },
];

export function NoticesTable({ notices }: NoticesTableProps) {
  if (notices.length === 0) {
    return (
      <EmptyState
        title="No hay avisos pendientes."
        description="Aquí aparecerán las pausas que superen su fecha prevista de reanudación."
      />
    );
  }
  return (
    <div
      role="region"
      aria-label="Tabla de avisos pendientes"
      tabIndex={0}
      className="overflow-x-auto rounded-base focus-visible:outline-2 focus-visible:outline-point"
    >
      <Table
        caption="Avisos pendientes"
        columns={COLUMNS}
        rows={notices}
        getRowKey={(notice) => `${notice.kind}:${notice.projectCode}`}
      />
    </div>
  );
}
