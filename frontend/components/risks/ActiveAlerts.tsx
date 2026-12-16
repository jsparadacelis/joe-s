"use client";

import { useId, useRef, useState } from "react";
import { isRepeatClick, placeError } from "@/components/risks/fields";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { StatusChip } from "@/components/ui/StatusChip";
import type { Alert } from "@/lib/alerts-api";
import type { Risk } from "@/lib/risks";

const ALREADY_PROPOSED = "Ya hay un riesgo propuesto o abierto para esta alerta.";

export type ActiveAlertsProps = {
  /** `null` when they could not be loaded. */
  alerts: readonly Alert[] | null;
  risks: readonly Risk[];
  propose: (alertCode: string) => Promise<Risk>;
  onProposed: (risk: Risk) => void;
};

/**
 * «Alertas activas de la ficha»: a person may turn an alert into a proposed risk. Nothing is accepted on its own: the
 * proposal waits in the register for a person to accept or dismiss it.
 */
export function ActiveAlerts({ alerts, risks, propose, onProposed }: ActiveAlertsProps) {
  const idPrefix = useId();
  const [status, setStatus] = useState<string | null>(null);
  const [alertText, setAlertText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  async function proposeFrom(code: string) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setStatus(null);
    setAlertText(null);
    try {
      const proposed = await propose(code);
      setStatus("Riesgo propuesto");
      onProposed(proposed);
    } catch (caught) {
      setAlertText(placeError(caught, []).message);
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  if (alerts === null) return <Notice tone="warn">No se pudieron cargar las alertas de la ficha.</Notice>;
  if (alerts.length === 0) return <p className="text-s text-muted">No hay alertas activas en la ficha.</p>;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <ul aria-label="Alertas activas de la ficha" className="flex min-w-0 flex-col">
        {alerts.map((alert) => {
          const taken = risks.some((r) => r.origin_alert === alert.code && (r.status === "proposed" || r.status === "open"));
          const reasonId = `${idPrefix}-${alert.code}`;
          return (
            <li key={alert.code} className="flex min-w-0 flex-col gap-2 border-b border-hair py-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex min-w-0 flex-col gap-1">
                <div>
                  <StatusChip tone={alert.severity === "warning" ? "warn" : "neutral"}>
                    {alert.severity === "warning" ? "Aviso" : "Información"}
                  </StatusChip>
                </div>
                <p className="text-m font-medium wrap-anywhere">{alert.message}</p>
                <p className="text-s text-muted wrap-anywhere">{alert.suggestion}</p>
                {taken ? (
                  <p id={reasonId} className="text-s text-muted">
                    {ALREADY_PROPOSED}
                  </p>
                ) : null}
              </div>
              <div className="shrink-0">
                <Button
                  size="sm"
                  disabled={taken || busy}
                  aria-describedby={taken ? reasonId : undefined}
                  onClick={(event) => {
                    if (!isRepeatClick(event)) void proposeFrom(alert.code);
                  }}
                >
                  Proponer riesgo
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      {status ? <Notice tone="ok">{status}</Notice> : null}
      {alertText ? <Notice tone="bad">{alertText}</Notice> : null}
    </div>
  );
}
