"use client";

import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ApiError, download as defaultDownload, type ApiDownload } from "@/lib/api";
import { safeFileName, saveBlob } from "@/lib/downloads";

export interface DownloadButtonProps {
  label: string;
  /** The file inside a sentence, with its article («el JSON»). */
  file: string;
  path: string;
  /** Name when the server gives none; its extension is the only one accepted. */
  fallbackName: string;
  /** Replaceable in tests. */
  download?: ApiDownload;
  save?: (blob: Blob, fileName: string) => void;
}

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";

type State = { kind: "idle" } | { kind: "busy" } | { kind: "done"; fileName: string } | { kind: "failed"; message: string };

/** Renders its pieces loose: the parent is a wrapping row where buttons stay together and an error takes its own line. */
export function DownloadButton({ label, file, path, fallbackName, download = defaultDownload, save = saveBlob }: DownloadButtonProps) {
  const [state, setState] = useState<State>({ kind: "idle" });
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  // The download in flight; a ref because two clicks can arrive before the disabled button is painted.
  const inFlight = useRef<AbortController | null>(null);
  const busy = state.kind === "busy";

  useEffect(
    () => () => {
      inFlight.current?.abort();
      inFlight.current = null;
    },
    [],
  );

  // The button loses the focus when it is disabled: give it back, unless the person moved it elsewhere.
  useEffect(() => {
    if ((state.kind === "done" || state.kind === "failed") && (!document.activeElement || document.activeElement === document.body)) {
      buttonRef.current?.focus();
    }
  }, [state]);

  async function start() {
    if (inFlight.current) return;
    const controller = new AbortController();
    inFlight.current = controller;
    setState({ kind: "busy" });
    let next: State;
    try {
      const { blob, contentDisposition } = await download(path, { signal: controller.signal });
      if (controller.signal.aborted) return;
      const fileName = safeFileName(contentDisposition, fallbackName);
      save(blob, fileName);
      next = { kind: "done", fileName };
    } catch (error) {
      if (controller.signal.aborted) return;
      next = { kind: "failed", message: error instanceof ApiError ? error.message : UNEXPECTED_MESSAGE };
    }
    inFlight.current = null;
    setState(next);
  }

  return (
    <>
      <Button ref={buttonRef} disabled={busy} onClick={start}>
        <Download aria-hidden="true" size={16} />
        {busy ? "Preparando…" : label}
      </Button>
      <span role="status" className="sr-only">
        {busy ? `Preparando ${file}…` : null}
        {state.kind === "done" ? `Descarga lista: ${state.fileName}` : null}
      </span>
      {state.kind === "failed" ? (
        <div className="order-last w-full">
          <Notice tone="bad">{`No se pudo descargar ${file}. ${state.message}`}</Notice>
        </div>
      ) : null}
    </>
  );
}
