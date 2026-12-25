"use client";

import { useId } from "react";
import { DownloadButton, type DownloadButtonProps } from "@/components/export/DownloadButton";
import { useCanExport } from "@/components/export/useCanExport";
import { Panel } from "@/components/ui/Panel";
import type { Me } from "@/lib/me";

export interface StudyExportPanelProps extends Pick<DownloadButtonProps, "download" | "save"> {
  meFetcher?: () => Promise<Me>;
}

const DESCRIPTION =
  "Todos los datos del estudio: proyectos, planes, entregables, riesgos, trámites y registro de auditoría. Incluye los correos del equipo: guarda el archivo con cuidado.";

/** RGB-44 · the whole study as a file, only for the roles that may export it. */
export function StudyExportPanel({ meFetcher, download, save }: StudyExportPanelProps) {
  const titleId = useId();
  if (!useCanExport(meFetcher)) return null;
  return (
    <Panel title="Exportar datos del estudio" titleId={titleId} description={DESCRIPTION}>
      <div className="flex flex-wrap items-start gap-3">
        <DownloadButton label="Descargar JSON" file="el JSON" path="/api/export/study.json" fallbackName="rgb-study.json" download={download} save={save} />
        <DownloadButton label="Descargar CSV (zip)" file="el CSV" path="/api/export/study.zip" fallbackName="rgb-study.zip" download={download} save={save} />
      </div>
    </Panel>
  );
}
