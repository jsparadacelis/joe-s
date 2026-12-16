"use client";

import { StatusChip, type StatusTone } from "@/components/ui/StatusChip";
import { Table, type TableColumn } from "@/components/ui/Table";
import {
  STATUS_LABELS,
  phaseLabel,
  type Deliverable,
  type DocumentStatus,
} from "@/lib/deliverables";

export interface DeliverableTableProps {
  deliverables: readonly Deliverable[];
  /** Opens the detail of the chosen document. */
  onOpen: (deliverable: Deliverable) => void;
}

const TONES: Record<DocumentStatus, StatusTone> = {
  draft: "neutral",
  in_review: "warn",
  approved: "ok",
  issued: "point",
  corrected: "warn",
  final: "ok",
  archived: "off",
};

/** The project's working documents: name (opens the detail), phase, state in words, version and folder link. */
export function DeliverableTable({ deliverables, onOpen }: DeliverableTableProps) {
  const columns: TableColumn<Deliverable>[] = [
    {
      key: "name",
      header: "Nombre",
      render: (deliverable) => (
        <button
          type="button"
          onClick={() => onOpen(deliverable)}
          className="inline-block min-w-48 wrap-anywhere text-left font-medium text-ink underline decoration-hair underline-offset-2 hover:decoration-ink"
        >
          {deliverable.name}
        </button>
      ),
    },
    {
      key: "phase",
      header: "Fase",
      render: (deliverable) => phaseLabel(deliverable.phase),
    },
    {
      key: "status",
      header: "Estado",
      render: (deliverable) => <StatusChip tone={TONES[deliverable.status]}>{STATUS_LABELS[deliverable.status]}</StatusChip>,
    },
    {
      key: "version",
      header: "Versión",
      align: "end",
      render: (deliverable) => `v${deliverable.version}`,
    },
    {
      key: "link",
      header: "Enlace",
      render: (deliverable) => (
        <a
          href={deliverable.folder_link}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Abrir carpeta de ${deliverable.name}`}
          className="font-medium text-ink underline decoration-hair underline-offset-2 hover:decoration-ink"
        >
          Abrir carpeta
        </a>
      ),
    },
  ];

  // The table scrolls inside its panel on a narrow window instead of widening the page.
  return (
    <div className="min-w-0 overflow-x-auto">
      <Table
        caption="Entregables del proyecto"
        columns={columns}
        rows={deliverables}
        getRowKey={(deliverable) => deliverable.id}
        emptyMessage="Aún no hay entregables. Crea el primero con el formulario de abajo."
      />
    </div>
  );
}
