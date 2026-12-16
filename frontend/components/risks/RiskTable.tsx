"use client";

import { StatusChip, type StatusTone } from "@/components/ui/StatusChip";
import { Table, type TableColumn } from "@/components/ui/Table";
import type { Member } from "@/lib/members";
import { IMPACT_LABELS, KIND_LABELS, STATUS_LABELS, formatDate, ownerLabel, type Impact, type Risk, type RiskStatus } from "@/lib/risks";

const STATUS_TONES: Record<RiskStatus, StatusTone> = { proposed: "point", open: "warn", closed: "ok", dismissed: "off" };
const IMPACT_TONES: Record<Impact, StatusTone> = { low: "neutral", medium: "warn", high: "bad" };

export type RiskTableProps = {
  risks: readonly Risk[];
  members: readonly Member[];
  selectedId: string | null;
  onOpen: (id: string) => void;
};

/** «Riesgos e incidencias del proyecto»: the status is always written, the colour only accompanies it. */
export function RiskTable({ risks, members, selectedId, onOpen }: RiskTableProps) {
  const columns: TableColumn<Risk>[] = [
    { key: "kind", header: "Tipo", render: (r) => KIND_LABELS[r.kind] },
    {
      key: "description",
      header: "Descripción",
      render: (r) => (
        <button
          type="button"
          onClick={() => onOpen(r.id)}
          className="min-w-48 wrap-anywhere rounded-base text-left font-medium text-ink underline decoration-hair underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-point"
        >
          {r.description}
        </button>
      ),
    },
    {
      key: "impact",
      header: "Impacto",
      render: (r) => (
        <StatusChip tone={IMPACT_TONES[r.impact]} variant="traffic-light">
          {IMPACT_LABELS[r.impact]}
        </StatusChip>
      ),
    },
    { key: "owner", header: "Propietario", render: (r) => <span className="wrap-anywhere">{ownerLabel(r.owner_id, members)}</span> },
    { key: "review", header: "Revisión", render: (r) => (r.review_on ? formatDate(r.review_on) : "—") },
    { key: "status", header: "Estado", render: (r) => <StatusChip tone={STATUS_TONES[r.status]}>{STATUS_LABELS[r.status]}</StatusChip> },
  ];
  return (
    <div className="min-w-0 overflow-x-auto">
      <Table
        caption="Riesgos e incidencias del proyecto"
        columns={columns}
        rows={risks}
        getRowKey={(r) => r.id}
        rowClassName={(r) => (r.id === selectedId ? "bg-surface-2" : "")}
        emptyMessage="Aún no hay riesgos ni incidencias. Registra el primero con el formulario de abajo."
      />
    </div>
  );
}
