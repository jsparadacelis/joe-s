import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHead } from "@/components/layout/PageHead";
import { RisksScreen } from "@/components/risks/RisksScreen";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { fetchProject } from "@/lib/projects";
import { risksApiFor } from "@/lib/risks";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Riesgos" };

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/** «Riesgos» tab (RGB-39): risks, issues and decisions read on the server; a PRY-EJ sample never touches the network. */
export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const head = <PageHead title={project.name} description={`${project.code} · Riesgos`} />;

  const api = risksApiFor(project.code);
  const [risks, decisions, members, alerts] = await Promise.allSettled([
    api.list(project.code),
    api.listDecisions(project.code),
    api.members(),
    api.alerts(project.code),
  ]);

  if (risks.status === "rejected" || decisions.status === "rejected") {
    const reason = risks.status === "rejected" ? risks.reason : decisions.status === "rejected" ? decisions.reason : null;
    return (
      <>
        {head}
        <Notice tone="bad">
          No se pudieron cargar los riesgos y las decisiones. {reason instanceof ApiError ? reason.message : UNEXPECTED_MESSAGE}
        </Notice>
      </>
    );
  }

  return (
    <>
      {head}
      <RisksScreen
        code={project.code}
        risks={risks.value}
        decisions={decisions.value}
        // Without the members the register still shows; owners then read «Persona desconocida».
        members={members.status === "fulfilled" ? members.value : []}
        alerts={alerts.status === "fulfilled" ? alerts.value : null}
      />
    </>
  );
}
