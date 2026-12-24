import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { PageHead } from "@/components/layout/PageHead";
import { Panel } from "@/components/ui/Panel";
import { SheetPdfDownload } from "@/components/export/SheetPdfDownload";
import { PhaseDeliverableForm } from "@/components/project/PhaseDeliverableForm";
import { ModeBanner } from "@/components/project/ModeBanner";
import { PhaseTimeline } from "@/components/project/PhaseTimeline";
import { ReliefViewer } from "@/components/project/relief/ReliefViewer";
import { TechnicalDataEditor } from "@/components/project/technical-data/TechnicalDataEditor";
import { TechnicalDataSync } from "@/components/project/technical-data/TechnicalDataSync";
import { BriefScreen } from "@/components/project/brief/BriefScreen";
import { PreliminaryScreen } from "@/components/project/preliminary/PreliminaryScreen";
import { ProjectSheet } from "@/components/project/sheet/ProjectSheet";
import { FrozenStartSummary } from "@/components/scoring/FrozenStartSummary";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { getBrief, type Brief } from "@/lib/brief";
import { createSamplePreliminaryApi, getPreliminaryPackage, type PreliminaryPackage } from "@/lib/preliminary";
import { fetchScoring, type Scoring } from "@/lib/scoring";
import { fetchProjectPlan, type ConfirmedPlan } from "@/lib/start";
import { fetchProjectSheet, type ProjectSheet as ProjectSheetModel } from "@/lib/sheet";
import { fetchSavedTechnicalData } from "@/lib/technical-data";
import { PHASES, phaseMode, parsePhaseId } from "@/lib/phases";
import { fetchDeliverable, fetchProject, fetchCadastralReference, isSampleProject } from "@/lib/projects";

type Props = { params: Promise<{ code: string; phase: string }> };

export const metadata: Metadata = { title: "Fase del proyecto" };

type SheetState = { sheet: ProjectSheetModel } | { empty: true } | { error: string };

/** The sheet never takes the page down: no sheet yet (404 `sheet_not_found`) and API failures become messages. */
async function loadSheet(code: string): Promise<SheetState> {
  try {
    return { sheet: await fetchProjectSheet(code) };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.status === 404 && error.code === "sheet_not_found") return { empty: true };
    return { error: error.message };
  }
}

type ReferenceState = { reference: string } | { error: string };

/** The sheet's cadastral reference never takes the page down: an API failure becomes a message and no reference. */
async function loadCadastralReference(code: string): Promise<ReferenceState> {
  try {
    return { reference: await fetchCadastralReference(code) };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    return { error: error.message };
  }
}

type BriefState = { brief: Brief } | { empty: true } | { error: string };

/** The brief never takes the page down: no brief yet (404 `brief_not_found`) and API failures become messages. */
async function loadBrief(code: string): Promise<BriefState> {
  try {
    return { brief: await getBrief(code) };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.status === 404 && error.code === "brief_not_found") return { empty: true };
    return { error: error.message };
  }
}

type PackageState = { pkg: PreliminaryPackage } | { empty: true } | { error: string };

/**
 * RGB-35: the preliminary package never takes the page down: no package yet (404 `package_not_found`, a preview before
 * phase 3) and API failures become messages. The PRY-EJ samples read it from the simulated API, never the network.
 */
async function loadPackage(code: string): Promise<PackageState> {
  try {
    const pkg = isSampleProject(code) ? await createSamplePreliminaryApi().get(code) : await getPreliminaryPackage(code);
    return { pkg };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.status === 404 && error.code === "package_not_found") return { empty: true };
    return { error: error.message };
  }
}

type FrozenStartState = { scoring: Scoring | null; plan: ConfirmedPlan | null } | { error: string };

/** RGB-16: the scoring and the baseline plan the promotion froze; an API failure becomes a message. */
async function loadFrozenStart(code: string): Promise<FrozenStartState> {
  try {
    const [scoring, plan] = await Promise.all([fetchScoring(code), fetchProjectPlan(code)]);
    return { scoring, plan };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    return { error: error.message };
  }
}

export default async function Page({ params }: Props) {
  const { code, phase: rawPhase } = await params;
  const viewedPhase = parsePhaseId(rawPhase);
  if (viewedPhase === null) notFound();
  const project = await fetchProject(code);
  if (!project) notFound();

  const deliverable = await fetchDeliverable(project.code, viewedPhase);
  const phase = PHASES[viewedPhase];
  const { currentPhase } = project;
  // RGB-14: a real opportunity (phase 0) can be scored; the samples have no scoring API.
  const canScore = viewedPhase === 0 && currentPhase === 0 && !isSampleProject(project.code);
  const mode = phaseMode(viewedPhase, currentPhase);
  // Technical data are reviewed in Briefing (phase 2); the relief is queried in Anteproyecto (phase 3).
  // RGB-18 production review: a real project takes it from its sheet (live, or the frozen v1 from phase 2 on).
  const referenceState = viewedPhase === 2 || viewedPhase === 3 ? await loadCadastralReference(project.code) : undefined;
  const sheetReference = referenceState && "reference" in referenceState ? referenceState.reference : "";
  // RGB-51: a real project's technical data are loaded by the editor from the API (in the browser, with the person's
  // session); only the fictitious samples are resolved here, from their local data.
  const savedSample = viewedPhase === 2 && isSampleProject(project.code) ? await fetchSavedTechnicalData(project.code) : undefined;

  // RGB-17a: the sheet belongs to phase 1 and only exists for real projects; no sheet yet is not an error.
  const sheetState = viewedPhase === 1 && !isSampleProject(project.code) ? await loadSheet(project.code) : undefined;

  // RGB-32b: the brief belongs to phase 2 and only exists for real projects; no brief yet is not an error.
  const briefState = viewedPhase === 2 && !isSampleProject(project.code) ? await loadBrief(project.code) : undefined;

  // RGB-35: phase 3 shows the preliminary package instead of the generic deliverable panel.
  const packageState = viewedPhase === 3 ? await loadPackage(project.code) : undefined;

  // RGB-16 audit fix: with phase 0 closed (already promoted) the frozen scoring and plan stay readable.
  const frozenStart =
    viewedPhase === 0 && currentPhase > 0 && !isSampleProject(project.code)
      ? await loadFrozenStart(project.code)
      : undefined;

  return (
    <>
      <PageHead
        title={project.name}
        description={`${project.code} · Fase ${phase.id}: ${phase.name}`}
        actions={
          canScore ? (
            <ButtonLink variant="primary" href={`/projects/${project.code}/scoring`}>
              Puntuar oportunidad
            </ButtonLink>
          ) : undefined
        }
      />
      <PhaseTimeline code={project.code} currentPhase={currentPhase} viewedPhase={viewedPhase} />
      <ModeBanner code={project.code} currentPhase={currentPhase} viewedPhase={viewedPhase} />
      {packageState ? null : (
        <Panel title={`Entregable · ${phase.name}`} description={`${phase.deliverable}. Autoridad para promover: ${phase.promoter}.`}>
          <PhaseDeliverableForm deliverable={deliverable} mode={mode} />
        </Panel>
      )}
      {frozenStart && "error" in frozenStart ? (
        <Notice tone="bad">
          No se pudieron cargar el scoring y el plan congelados. {frozenStart.error}
        </Notice>
      ) : null}
      {frozenStart && !("error" in frozenStart) ? (
        <FrozenStartSummary scoring={frozenStart.scoring} plan={frozenStart.plan} />
      ) : null}
      {sheetState && "sheet" in sheetState ? (
        <ProjectSheet
          sheet={sheetState.sheet}
          // RGB-44: an opportunity (phase 0) has no sheet to export. The key drops a download of another project.
          actions={currentPhase > 0 ? <SheetPdfDownload key={project.code} code={project.code} /> : undefined}
        />
      ) : null}
      {sheetState && "empty" in sheetState ? <Notice>Todavía no hay ficha para este proyecto.</Notice> : null}
      {sheetState && "error" in sheetState ? <Notice tone="bad">No se pudo cargar la ficha del proyecto. {sheetState.error}</Notice> : null}
      {referenceState && "error" in referenceState ? (
        <Notice tone="bad">No se pudo cargar la referencia catastral de la ficha. {referenceState.error}</Notice>
      ) : null}
      {/* The brief's promote panel follows the technical data changed in the editor, without a reload. */}
      <TechnicalDataSync>
        {viewedPhase === 2 ? (
          <TechnicalDataEditor
            projectCode={project.code}
            cadastralReference={savedSample?.cadastralReference ?? sheetReference}
            sheetReference={sheetReference}
            initial={isSampleProject(project.code) ? savedSample : undefined}
            mode={mode}
          />
        ) : null}
        {briefState && "brief" in briefState ? <BriefScreen brief={briefState.brief} /> : null}
      </TechnicalDataSync>
      {briefState && "empty" in briefState ? <Notice>Todavía no hay brief para este proyecto.</Notice> : null}
      {briefState && "error" in briefState ? <Notice tone="bad">No se pudo cargar el brief. {briefState.error}</Notice> : null}
      {packageState && "pkg" in packageState ? <PreliminaryScreen preliminaryPackage={packageState.pkg} /> : null}
      {packageState && "empty" in packageState ? <Notice>Todavía no hay paquete de anteproyecto para este proyecto.</Notice> : null}
      {packageState && "error" in packageState ? (
        <Notice tone="bad">No se pudo cargar el paquete de anteproyecto. {packageState.error}</Notice>
      ) : null}
      {viewedPhase === 3 ? <ReliefViewer projectCode={project.code} initialReference={sheetReference} /> : null}
    </>
  );
}
