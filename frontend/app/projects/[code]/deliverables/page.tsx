import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { DeliverablesScreen } from "@/components/deliverables/DeliverablesScreen";
import { PageHead } from "@/components/layout/PageHead";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { deliverablesApiFor, type Deliverable } from "@/lib/deliverables";
import { fetchProject } from "@/lib/projects";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Entregables" };

const LOAD_ERROR = "No se pudieron cargar los entregables.";

export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const head = <PageHead title={project.name} description={`${project.code} · Entregables`} />;

  let deliverables: Deliverable[] | null = null;
  let error: string | null = null;
  try {
    // The PRY-EJ samples answer from the simulated API; a real project reads the API on the server.
    deliverables = await deliverablesApiFor(project.code).list(project.code);
  } catch (caught) {
    error = caught instanceof ApiError ? caught.message : "Inténtalo de nuevo.";
  }

  if (deliverables === null) {
    return (
      <>
        {head}
        <Notice tone="bad">{`${LOAD_ERROR} ${error ?? "Inténtalo de nuevo."}`}</Notice>
      </>
    );
  }

  return (
    <>
      {head}
      <DeliverablesScreen code={project.code} currentPhase={project.currentPhase} deliverables={deliverables} />
    </>
  );
}
