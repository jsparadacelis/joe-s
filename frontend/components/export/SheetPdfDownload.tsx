"use client";

import { DownloadButton, type DownloadButtonProps } from "@/components/export/DownloadButton";
import { useCanExport } from "@/components/export/useCanExport";
import type { Me } from "@/lib/me";

export interface SheetPdfDownloadProps extends Pick<DownloadButtonProps, "download" | "save"> {
  code: string;
  meFetcher?: () => Promise<Me>;
}

/** RGB-44 · the project sheet as a PDF, only for the roles that may export it. */
export function SheetPdfDownload({ code, meFetcher, download, save }: SheetPdfDownloadProps) {
  if (!useCanExport(meFetcher)) return null;
  return (
    <div className="flex flex-wrap items-start gap-3">
      <DownloadButton
        label="Descargar PDF"
        file="el PDF"
        path={`/api/projects/${encodeURIComponent(code)}/sheet.pdf`}
        fallbackName={`rgb-sheet-${code}.pdf`}
        download={download}
        save={save}
      />
    </div>
  );
}
