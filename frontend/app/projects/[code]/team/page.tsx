import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHead } from "@/components/layout/PageHead";
import { ProjectTeamEditor } from "@/components/project/ProjectTeamEditor";
import { Notice } from "@/components/ui/Notice";
import { fetchProject, isSampleProject } from "@/lib/projects";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Equipo del proyecto" };

export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  return (
    <>
      <PageHead title={project.name} description={`${project.code} · Equipo`} />
      {/* The sample projects (PRY-EJ-00N) live in the front end only: there is no team API behind them. */}
      {isSampleProject(project.code) ? (
        <Notice tone="info">Proyecto de ejemplo: el equipo solo se gestiona en proyectos reales.</Notice>
      ) : (
        <ProjectTeamEditor code={project.code} />
      )}
    </>
  );
}
