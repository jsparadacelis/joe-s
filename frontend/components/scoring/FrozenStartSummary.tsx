import { Panel } from "@/components/ui/Panel";
import { Table, type TableColumn } from "@/components/ui/Table";
import { PHASES } from "@/lib/phases";
import { RECOMMENDATION_LABELS, formatScore, formatScoredAt, type Scoring } from "@/lib/scoring";
import type { ConfirmedPlan } from "@/lib/start";

interface FrozenWeek {
  phase: string;
  weeks: number;
}

const COLUMNS: TableColumn<FrozenWeek>[] = [
  { key: "phase", header: "Fase", render: (row) => row.phase },
  {
    key: "weeks",
    header: "Semanas",
    align: "end",
    render: (row) => row.weeks,
  },
];

function weeksOf(plan: ConfirmedPlan): FrozenWeek[] {
  return PHASES.slice(1).map((phase, index) => ({
    phase: phase.name,
    weeks: plan.weeksByPhase[index],
  }));
}

interface FrozenStartSummaryProps {
  scoring: Scoring | null;
  plan: ConfirmedPlan | null;
}

/**
 * RGB-16 audit fix: what the promotion froze when phase 0 closed (score, threshold,
 * recommendation and the baseline plan), shown in read-only mode.
 */
export function FrozenStartSummary({ scoring, plan }: FrozenStartSummaryProps) {
  return (
    <Panel
      title="Scoring y plan congelados"
      description="Quedaron congelados al promover a Inicio y no se pueden editar."
    >
      <div className="flex flex-col gap-5">
        <section aria-label="Scoring congelado" className="flex flex-col gap-2.5">
          <h3 className="text-m font-semibold">Scoring</h3>
          {scoring === null ? (
            <p className="text-s text-muted">No hay scoring guardado.</p>
          ) : (
            <dl className="grid gap-2 text-m sm:grid-cols-2 lg:grid-cols-4">
              <div className="flex flex-col gap-0.5">
                <dt className="text-xs text-muted">Nota</dt>
                <dd className="font-semibold tabular-nums">{formatScore(scoring.score)}</dd>
              </div>
              <div className="flex flex-col gap-0.5">
                <dt className="text-xs text-muted">Umbral</dt>
                <dd className="font-semibold tabular-nums">{scoring.threshold}</dd>
              </div>
              <div className="flex flex-col gap-0.5">
                <dt className="text-xs text-muted">Recomendación</dt>
                <dd className="font-semibold">{RECOMMENDATION_LABELS[scoring.recommendation]}</dd>
              </div>
              <div className="flex flex-col gap-0.5">
                <dt className="text-xs text-muted">Guardado</dt>
                <dd>
                  {`v${scoring.version} · ${formatScoredAt(scoring.scoredAt)} (UTC)`}
                </dd>
              </div>
            </dl>
          )}
        </section>

        <section aria-label="Plan congelado" className="flex flex-col gap-2.5">
          <h3 className="text-m font-semibold">Plan de la línea base</h3>
          {plan === null ? (
            <p className="text-s text-muted">No hay plan confirmado.</p>
          ) : (
            // A two-column label–value table stays narrow so each figure sits next to its phase.
            <div className="flex max-w-md flex-col gap-2.5">
              <Table
                caption="Plan de la línea base"
                columns={COLUMNS}
                rows={weeksOf(plan)}
                getRowKey={(row) => row.phase}
              />
              <p className="px-3.5 text-right text-m font-semibold tabular-nums">
                {`Total: ${plan.total} semanas`}
              </p>
            </div>
          )}
        </section>
      </div>
    </Panel>
  );
}
