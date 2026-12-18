import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHead } from "@/components/layout/PageHead";
import { ChangeRequestsScreen } from "@/components/change-requests/ChangeRequestsScreen";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { changeRequestsApiFor } from "@/lib/change-requests";
import { fetchProject } from "@/lib/projects";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Cambios" };

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/** «Cambios» tab (RGB-38): the change register of the project, read on the server (simulated for PRY-EJ samples). */
export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const api = changeRequestsApiFor(project.code);
  const [changes, deliverables] = await Promise.allSettled([api.list(project.code), api.deliverables(project.code)]);
  return (
    <>
      <PageHead title={project.name} description={`${project.code} · Cambios`} />
      {changes.status === "fulfilled" ? (
        <ChangeRequestsScreen
          code={project.code}
          changeRequests={changes.value}
          // Without deliverables the register still works: documents can only be links.
          deliverables={deliverables.status === "fulfilled" ? deliverables.value : []}
        />
      ) : (
        <Notice tone="bad">
          {"No se pudieron cargar los cambios. "}
          {changes.reason instanceof ApiError ? changes.reason.message : UNEXPECTED_MESSAGE}
        </Notice>
      )}
    </>
  );
}
