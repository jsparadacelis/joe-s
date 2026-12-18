import { Notice } from "@/components/ui/Notice";
import { StatusChip, type StatusTone } from "@/components/ui/StatusChip";
import { PHASES } from "@/lib/phases";
import {
  REASON_LABEL,
  TRAFFIC_LIGHT_LABEL,
  formatDate,
  formatWeeks,
  consumptionPercent,
  consumptionTrafficLight,
  type TimingPlan,
  type TrafficLight,
} from "@/lib/timing";

export const TRAFFIC_LIGHT_TONE: Record<TrafficLight, StatusTone> = { green: "ok", amber: "warn", red: "bad" };

function Stat({ label, children }: { label: string; children: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-base border border-hair bg-surface p-3.5">
      <span className="text-xs font-medium text-muted">{label}</span>
      <p className="text-l font-semibold">{children}</p>
    </div>
  );
}

export type TimingSummaryProps = {
  plan: TimingPlan;
  /**
   * The notice that describes the active pause. Off when another block of the page already describes it
   * (the pause manager of a real project, RGB-23 B); «Reloj parado» stays in the summary either way.
   */
  showPauseNotice?: boolean;
};

export function TimingSummary({ plan, showPauseNotice = true }: TimingSummaryProps) {
  const deviation = plan.deviationWeeks > 0 ? `+${formatWeeks(plan.deviationWeeks)}` : formatWeeks(plan.deviationWeeks);
  const current = plan.phases.find((f) => f.phase === plan.currentPhase);
  const trafficLight = current ? consumptionTrafficLight(current.activeWeeks, current.plannedWeeks) : null;
  const pause = plan.activePause;
  return (
    <div className="flex flex-col gap-3.5">
      {pause && showPauseNotice ? (
        <Notice tone="warn">
          Proyecto en pausa desde el {formatDate(pause.from)}. Motivo: {REASON_LABEL[pause.reason]}. Reanudación
          prevista el {formatDate(pause.expectedResumption)}.
        </Notice>
      ) : null}
      <div className="grid grid-cols-5 gap-3.5">
        <Stat label="Total activo frente al plan">{`${formatWeeks(plan.totalActiveWeeks)} / ${formatWeeks(plan.totalPlannedWeeks)} sem`}</Stat>
        <Stat label="Pausa">{`${formatWeeks(plan.totalPausedWeeks)} sem en pausa`}</Stat>
        <Stat label="Calendario total">{`${formatWeeks(plan.calendarWeeks)} sem de calendario`}</Stat>
        <Stat label="Desviación">{`${deviation} sem de desviación`}</Stat>
        {current && trafficLight ? (
          <div className="flex flex-col gap-1 rounded-base border border-hair bg-surface p-3.5">
            <span className="text-xs font-medium text-muted">Fase actual · {PHASES[plan.currentPhase].name}</span>
            <p className="text-l font-semibold">{consumptionPercent(current.activeWeeks, current.plannedWeeks)} %</p>
            {pause ? (
              // Paused: the weeks are frozen, so the phase gets no traffic light (it is not progressing).
              <>
                <span>
                  <StatusChip tone="off">Reloj parado</StatusChip>
                </span>
                <span className="text-xs text-muted">Las semanas activas no avanzan desde el {formatDate(pause.from)}.</span>
              </>
            ) : (
              <span>
                <StatusChip tone={TRAFFIC_LIGHT_TONE[trafficLight]} variant="traffic-light">
                  {TRAFFIC_LIGHT_LABEL[trafficLight]}
                </StatusChip>
              </span>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
