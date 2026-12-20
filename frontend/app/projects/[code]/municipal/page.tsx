import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHead } from "@/components/layout/PageHead";
import { MunicipalScreen } from "@/components/municipal/MunicipalScreen";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { deliverablesApiFor } from "@/lib/deliverables";
import { municipalApiFor } from "@/lib/municipal";
import { fetchProject } from "@/lib/projects";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Trámite municipal" };

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/**
 * «Trámite municipal» tab (RGB-37): the procedure and the project's deliverables read on the server; a PRY-EJ sample
 * never touches the network.
 */
export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const head = <PageHead title={project.name} description={`${project.code} · Trámite municipal`} />;

  const [reading, deliverables] = await Promise.allSettled([
    municipalApiFor(project.code).get(project.code),
    deliverablesApiFor(project.code).list(project.code),
  ]);

  if (reading.status === "rejected") {
    return (
      <>
        {head}
        <Notice tone="bad">
          No se pudo cargar el trámite municipal. {reading.reason instanceof ApiError ? reading.reason.message : UNEXPECTED_MESSAGE}
        </Notice>
      </>
    );
  }

  return (
    <>
      {head}
      <MunicipalScreen
        code={project.code}
        reading={reading.value}
        // Without the deliverables the procedure still shows; they are then named «Entregable».
        deliverables={deliverables.status === "fulfilled" ? deliverables.value : []}
      />
    </>
  );
}
