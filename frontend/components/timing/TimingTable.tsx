import { StatusChip } from "@/components/ui/StatusChip";
import { Table, type TableColumn } from "@/components/ui/Table";
import { TRAFFIC_LIGHT_TONE } from "@/components/timing/TimingSummary";
import { PHASES, phaseState, type PhaseState } from "@/lib/phases";
import {
  TRAFFIC_LIGHT_LABEL,
  consumptionPercent,
  consumptionTrafficLight,
  formatWeeks,
  type PlannedPhase,
  type TrafficLight,
  type PhaseTiming,
} from "@/lib/timing";

const STATE_LABEL: Record<PhaseState, string> = { done: "Hecha", current: "Actual", upcoming: "Pendiente" };
const BAR_COLOR: Record<TrafficLight, string> = { green: "bg-ok", amber: "bg-warn", red: "bg-bad" };

/** `frozen`: the current phase of a paused project; its weeks do not advance, so it gets no traffic light. */
function ConsumptionBar({ phase, frozen }: { phase: PhaseTiming; frozen: boolean }) {
  const percent = consumptionPercent(phase.activeWeeks, phase.plannedWeeks);
  const trafficLight = consumptionTrafficLight(phase.activeWeeks, phase.plannedWeeks);
  return (
    <div className="flex items-center gap-2.5">
      <div
        role="progressbar"
        aria-label={`Consumo de ${PHASES[phase.phase].name}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        className="h-2 w-28 flex-none overflow-hidden rounded-full bg-surface-2"
      >
        <div
          className={`h-full rounded-full ${frozen ? "bg-off" : BAR_COLOR[trafficLight]}`}
          style={{ width: `${Math.min(percent, 100)}%` }}
        />
      </div>
      <span className="w-12 flex-none text-right text-s tabular-nums">{percent} %</span>
      {frozen ? (
        <StatusChip tone="off">Reloj parado</StatusChip>
      ) : phase.activeWeeks > 0 ? (
        <StatusChip tone={TRAFFIC_LIGHT_TONE[trafficLight]} variant="traffic-light">
          {TRAFFIC_LIGHT_LABEL[trafficLight]}
        </StatusChip>
      ) : null}
    </div>
  );
}

export type TimingTableProps = {
  phases: readonly PhaseTiming[];
  currentPhase: PlannedPhase;
  /** The project is paused: the current phase shows «Reloj parado» instead of a traffic light (RGB-23 B). */
  paused?: boolean;
};

export function TimingTable({ phases, currentPhase, paused = false }: TimingTableProps) {
  const columns: TableColumn<PhaseTiming>[] = [
    { key: "phase", header: "Fase", render: (f) => `${f.phase}. ${PHASES[f.phase].name}` },
    { key: "plan", header: "Plan", render: (f) => formatWeeks(f.plannedWeeks) },
    { key: "active", header: "Activas", render: (f) => formatWeeks(f.activeWeeks) },
    { key: "pause", header: "Pausa", render: (f) => formatWeeks(f.pausedWeeks) },
    {
      key: "state",
      header: "Estado",
      render: (f) => {
        const state = phaseState(f.phase, currentPhase);
        return (
          <StatusChip tone={state === "done" ? "ok" : state === "current" ? "point" : "neutral"}>
            {STATE_LABEL[state]}
          </StatusChip>
        );
      },
    },
    { key: "consumption", header: "Consumo", render: (f) => <ConsumptionBar phase={f} frozen={paused && f.phase === currentPhase} /> },
  ];
  return (
    <Table
      caption="Plan, semanas activas, pausa y consumo por fase"
      columns={columns}
      rows={phases}
      getRowKey={(f) => String(f.phase)}
    />
  );
}
