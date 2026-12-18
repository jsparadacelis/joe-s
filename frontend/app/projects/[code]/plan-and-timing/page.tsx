import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { EmptyState } from "@/components/layout/EmptyState";
import { PageHead } from "@/components/layout/PageHead";
import { Panel } from "@/components/ui/Panel";
import { Notice } from "@/components/ui/Notice";
import { PauseManager } from "@/components/timing/PauseManager";
import { NextMilestoneEditor } from "@/components/timing/NextMilestoneEditor";
import { PauseHistory } from "@/components/timing/PauseHistory";
import { RefreshingPauseManager } from "@/components/timing/RefreshingPauseManager";
import { TimingSummary } from "@/components/timing/TimingSummary";
import { TimingTable } from "@/components/timing/TimingTable";
import { ApiError } from "@/lib/api";
import { fetchNextMilestone } from "@/lib/next-milestone";
import { fetchPauses } from "@/lib/pauses";
import { fetchProject, isSampleProject } from "@/lib/projects";
import { fetchTimingPlan, type TimingPlan } from "@/lib/timing";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Plan y tiempos" };

type Loaded<T> = { value: T; error: null } | { value: null; error: string };

/** A failed load becomes a message for a Notice instead of breaking the page. */
async function load<T>(promise: Promise<T>, fallback: string): Promise<Loaded<T>> {
  try {
    return { value: await promise, error: null };
  } catch (error) {
    return { value: null, error: error instanceof ApiError ? error.message : fallback };
  }
}

function TimingPanels({ plan, showPauseNotice }: { plan: TimingPlan; showPauseNotice: boolean }) {
  return (
    <>
      <TimingSummary plan={plan} showPauseNotice={showPauseNotice} />
      <Panel title="Consumo por fase" description="Semanas activas frente al plan de cada fase.">
        <TimingTable phases={plan.phases} currentPhase={plan.currentPhase} paused={plan.activePause !== null} />
      </Panel>
    </>
  );
}

function PauseHistoryPanel({ plan }: { plan: TimingPlan }) {
  return (
    <Panel title="Historial de pausas">
      <PauseHistory pauses={plan.pauses} />
    </Panel>
  );
}

export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const head = <PageHead title={project.name} description={`${project.code} · Plan y tiempos`} />;

  // The PRY-EJ samples keep their sample plan and touch no API; an opportunity (phase 0) has no plan yet.
  if (isSampleProject(project.code) || project.currentPhase === 0) {
    const plan = project.currentPhase === 0 ? null : await fetchTimingPlan(project.code);
    return (
      <>
        {head}
        {plan ? (
          <>
            <TimingPanels plan={plan} showPauseNotice />
            <PauseHistoryPanel plan={plan} />
          </>
        ) : (
          <EmptyState title="Sin plan hasta promover" description="El plan de semanas se genera al promover el proyecto desde la fase 0." />
        )}
      </>
    );
  }

  // RGB-23 (B): a real project past phase 0 reads its clock from the API; RGB-21 pauses and the RGB-11 (B)
  // next milestone are edited here too. Each load fails on its own, as an alert.
  const [timing, pauses, milestone] = await Promise.all([
    load(fetchTimingPlan(project.code), "No se pudo cargar el plan de semanas. Inténtalo de nuevo."),
    load(fetchPauses(project.code), "No se pudieron cargar las pausas. Inténtalo de nuevo."),
    load(fetchNextMilestone(project.code), "No se pudo cargar el próximo hito. Inténtalo de nuevo."),
  ]);
  const plan = timing.value;

  const milestoneBlock = (
    <>
      {milestone.value ? <NextMilestoneEditor code={project.code} initial={milestone.value} /> : null}
      {milestone.error ? <Notice tone="bad">{milestone.error}</Notice> : null}
    </>
  );
  const pausesError = pauses.error ? <Notice tone="bad">{pauses.error}</Notice> : null;

  if (plan) {
    // One description of each pause fact: the pause manager owns the active pause (and its actions), the
    // timing history owns the list (with weeks and the ongoing pause). The summary only adds «Reloj parado»,
    // plus its pause notice when the pause manager could not be loaded.
    return (
      <>
        {head}
        <TimingPanels plan={plan} showPauseNotice={pauses.value === null} />
        {milestoneBlock}
        {pauses.value ? <RefreshingPauseManager code={project.code} initial={pauses.value} /> : null}
        {pausesError}
        <PauseHistoryPanel plan={plan} />
      </>
    );
  }

  return (
    <>
      {head}
      {timing.error ? (
        <Notice tone="bad">{timing.error}</Notice>
      ) : (
        <Panel title="Semanas del plan" description="El plan base de semanas todavía no está confirmado.">
          <p className="text-m text-muted">Sin calcular</p>
        </Panel>
      )}
      {milestoneBlock}
      {pauses.value ? <PauseManager code={project.code} initial={pauses.value} /> : null}
      {pausesError}
    </>
  );
}
