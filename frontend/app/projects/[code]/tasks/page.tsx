import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHead } from "@/components/layout/PageHead";
import { TasksScreen } from "@/components/tasks/TasksScreen";
import { ApiError } from "@/lib/api";
import { fetchProject } from "@/lib/projects";
import { tasksApiFor } from "@/lib/tasks";

type Props = { params: Promise<{ code: string }> };

export const metadata: Metadata = { title: "Tareas y semana" };

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

/** «Tareas y semana» tab (RGB-40): task board and weekly commitments read on the server; PRY-EJ samples are local. */
export default async function Page({ params }: Props) {
  const { code } = await params;
  const project = await fetchProject(code);
  if (!project) notFound();
  const head = <PageHead title={project.name} description={`${project.code} · Tareas y semana`} />;

  const api = tasksApiFor(project.code);
  const [board, members] = await Promise.allSettled([api.board(project.code), api.members()]);

  const initialBoard = board.status === "fulfilled" ? board.value : null;
  const initialPhase = board.status === "fulfilled" ? board.value.phase : project.currentPhase;
  const initialError =
    board.status === "rejected"
      ? `No se pudo cargar el tablero de tareas. ${
          board.reason instanceof ApiError ? board.reason.message : UNEXPECTED_MESSAGE
        }`
      : null;

  return (
    <>
      {head}
      <TasksScreen
        code={project.code}
        initialBoard={initialBoard}
        initialPhase={initialPhase}
        initialError={initialError}
        // Without the members the board still shows; assignees then read «Persona desconocida».
        members={members.status === "fulfilled" ? members.value : []}
      />
    </>
  );
}
