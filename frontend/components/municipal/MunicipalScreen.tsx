"use client";

import { useEffect, useRef, useState } from "react";
import { ExpectedResumptionForm } from "@/components/municipal/ExpectedResumptionForm";
import { LicenseForm } from "@/components/municipal/LicenseForm";
import { OpenRequirement } from "@/components/municipal/OpenRequirement";
import { RequirementForm } from "@/components/municipal/RequirementForm";
import { RequirementHistory } from "@/components/municipal/RequirementHistory";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import { StatusChip, type StatusTone } from "@/components/ui/StatusChip";
import type { Deliverable } from "@/lib/deliverables";
import { todayIsoDate } from "@/lib/today";
import {
  EDIT_REASON,
  PRESENT_UNAVAILABLE,
  STATUS_LABELS,
  formatDate,
  municipalApiFor,
  openRequirement,
  type MunicipalApi,
  type MunicipalProcedure,
  type MunicipalReading,
  type MunicipalStatus,
} from "@/lib/municipal";

export interface MunicipalScreenProps {
  code: string;
  reading: MunicipalReading;
  /** The project's deliverables: their names, and the issued ones a requirement can be linked to. */
  deliverables: Deliverable[];
  /** AAAA-MM-DD; defaults to the local date. */
  today?: string;
  /** Simulated for the PRY-EJ samples, HTTP otherwise. */
  api?: MunicipalApi;
}

const TONES: Record<MunicipalStatus, StatusTone> = { presented: "point", requirement: "warn", corrected: "point", granted: "ok" };
const READ_ONLY_REASON_ID = "municipal-read-only-reason";

const STATUS_TEXTS: Record<MunicipalStatus, string> = {
  presented: "El plan de tiempos está en pausa a la espera de la respuesta del ayuntamiento.",
  requirement: "El ayuntamiento ha pedido una subsanación: completa las tareas y preséntala.",
  corrected: "Subsanación presentada: el plan de tiempos está en pausa a la espera de la respuesta del ayuntamiento.",
  granted: "El ayuntamiento ha concedido la licencia.",
};

/**
 * «Trámite municipal» tab of a project (RGB-37): presentation, requirements with their tasks and correction, and the
 * granted license. An internal record of phase 4 milestones: it never changes the project's phase.
 */
export function MunicipalScreen({ code, reading, deliverables: initialDeliverables, today, api: given }: MunicipalScreenProps) {
  // One API per screen: the simulated one keeps its state while the screen lives.
  const [fallbackApi] = useState(() => given ?? municipalApiFor(code));
  const api = given ?? fallbackApi;
  const [day] = useState(() => today ?? todayIsoDate());
  const [procedure, setProcedure] = useState<MunicipalProcedure | null>(reading.procedure);
  const [deliverables, setDeliverables] = useState(initialDeliverables);
  const [notice, setNotice] = useState<{ text: string; key: number } | null>(null);
  const noticeRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // The form that was used may have disappeared: the focus goes to the announcement.
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  function changed(updated: MunicipalProcedure, text: string) {
    setProcedure(updated);
    setNotice((current) => ({ text, key: (current?.key ?? 0) + 1 }));
  }

  const issued = deliverables.filter((d) => d.status === "issued");
  const open = procedure ? openRequirement(procedure) : null;
  const actions = procedure?.permissions.actions ?? [];
  const readOnly = procedure !== null && !procedure.permissions.can_edit_project && procedure.status !== "granted";

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {notice ? (
        <Notice key={notice.key} tone="ok" tabIndex={-1} ref={noticeRef}>
          {notice.text}
        </Notice>
      ) : null}

      <Panel
        title="Estado del trámite"
        titleId="municipal-status"
        description="Seguimiento interno de la licencia municipal en la fase 4 · Proyecto básico. No cambia la fase del proyecto."
      >
        {procedure ? (
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip tone={TONES[procedure.status]}>{STATUS_LABELS[procedure.status]}</StatusChip>
              <p className="text-s text-muted">
                Presentado el {formatDate(procedure.presented_on)}
                {procedure.granted_on ? ` · Concedida el ${formatDate(procedure.granted_on)}` : ""} · Versión {procedure.version}
              </p>
            </div>
            <p className="text-m">{STATUS_TEXTS[procedure.status]}</p>
            {procedure.expected_answer ? (
              <p className="text-s text-muted">Respuesta prevista: {formatDate(procedure.expected_answer)}</p>
            ) : null}
            {readOnly ? (
              <p id={READ_ONLY_REASON_ID} className="text-s text-muted">
                {EDIT_REASON}
              </p>
            ) : null}
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <p className="text-m">
              Aún no se ha presentado el trámite al ayuntamiento. Al presentarlo, el plan de tiempos se pausa hasta su respuesta.
            </p>
            {reading.can_present ? (
              <ExpectedResumptionForm
                name="Presentar trámite"
                idPrefix="municipal-present"
                today={day}
                submitLabel="Presentar"
                onSubmit={async (expected) => changed(await api.present(code, expected), "Trámite presentado.")}
              />
            ) : (
              <p className="text-s text-muted">{PRESENT_UNAVAILABLE}</p>
            )}
          </div>
        )}
      </Panel>

      {procedure && open ? (
        <OpenRequirement
          key={open.id}
          code={code}
          procedure={procedure}
          requirement={open}
          deliverables={deliverables}
          today={day}
          readOnlyReasonId={readOnly ? READ_ONLY_REASON_ID : undefined}
          toggleTask={async (taskId, done) => {
            setProcedure(await api.toggleTask(code, open.id, taskId, done));
          }}
          correct={async (expected) => changed(await api.correct(code, open.id, expected), "Subsanación presentada.")}
        />
      ) : null}

      {procedure && actions.includes("require") ? (
        <Panel
          title="Registrar requerimiento"
          description="Lo que pide el ayuntamiento, su plazo y las tareas para subsanarlo. Cierra la espera del ayuntamiento."
        >
          <RequirementForm
            today={day}
            issued={issued}
            onSubmit={async (input) => {
              const updated = await api.require(code, input);
              const latest = updated.requirements.at(-1);
              if (latest) {
                // The live document is now the correction (version n+1): it can no longer be chosen as issued.
                setDeliverables((list) =>
                  list.map((d) =>
                    d.id === latest.correction_deliverable_id ? { ...d, status: "corrected", version: latest.correction_version } : d,
                  ),
                );
              }
              changed(updated, "Requerimiento registrado.");
            }}
          />
        </Panel>
      ) : null}

      {procedure && actions.includes("grant") ? (
        <Panel title="Conceder licencia" description="La licencia concedida cierra el trámite; anota sus condiciones.">
          <LicenseForm onSubmit={async (conditions) => changed(await api.grant(code, conditions), "Licencia registrada.")} />
        </Panel>
      ) : null}

      {procedure?.status === "granted" ? (
        <Panel title="Licencia concedida" description={procedure.granted_on ? `Concedida el ${formatDate(procedure.granted_on)}.` : undefined}>
          <ul aria-label="Condiciones de la licencia" className="flex list-disc flex-col gap-1 pl-5 text-m">
            {procedure.license_conditions.map((condition, index) => (
              <li key={index} className="wrap-anywhere">
                {condition}
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}

      {procedure ? (
        <Panel title="Requerimientos" description="Todos los requerimientos del trámite, con la versión emitida y su corrección.">
          <RequirementHistory code={code} requirements={procedure.requirements} deliverables={deliverables} />
        </Panel>
      ) : null}
    </div>
  );
}
