"use client";

import { useCallback, useEffect, useState } from "react";
import { NoticesTable } from "@/components/notices/NoticesTable";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ApiError } from "@/lib/api";
import { fetchNotices, type Notices } from "@/lib/notices";

export interface NoticesViewProps {
  fetcher?: () => Promise<Notices>;
}

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const defaultFetcher = () => fetchNotices();

export function NoticesView({ fetcher = defaultFetcher }: NoticesViewProps) {
  const [data, setData] = useState<Notices | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetcher().then(
      (loaded) => {
        if (cancelled) return;
        setData(loaded);
        setLoadError(null);
      },
      (error: unknown) => {
        if (!cancelled) setLoadError(error instanceof ApiError ? error.message : UNEXPECTED_MESSAGE);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [fetcher, attempt]);

  const retry = useCallback(() => {
    setLoadError(null);
    setAttempt((n) => n + 1);
  }, []);

  if (loadError !== null) {
    return (
      <div className="flex flex-col items-start gap-3">
        <Notice tone="bad">{loadError}</Notice>
        <Button onClick={retry}>Reintentar</Button>
      </div>
    );
  }
  if (data === null) return <p role="status" className="text-s text-muted">Cargando los avisos…</p>;
  return <NoticesTable notices={data.notices} />;
}
