"use client";

import { useEffect, useRef, useState } from "react";
import { ActiveAlerts } from "@/components/risks/ActiveAlerts";
import { DecisionsRegister } from "@/components/risks/DecisionsRegister";
import { NewRiskForm } from "@/components/risks/NewRiskForm";
import { RiskDetail } from "@/components/risks/RiskDetail";
import { RiskTable } from "@/components/risks/RiskTable";
import { Panel } from "@/components/ui/Panel";
import type { Alert } from "@/lib/alerts-api";
import type { Member } from "@/lib/members";
import { localToday, risksApiFor, type Decision, type Risk, type RiskAction, type RisksApi } from "@/lib/risks";

export interface RisksScreenProps {
  code: string;
  risks: Risk[];
  decisions: Decision[];
  members: Member[];
  /** `null` when the active alerts of the sheet could not be loaded. */
  alerts: Alert[] | null;
  /** AAAA-MM-DD; defaults to the local date. Decisions cannot be dated after it. */
  today?: string;
  /** Simulated for the PRY-EJ samples, HTTP otherwise. */
  api?: RisksApi;
}

/** «Riesgos» tab of a project (RGB-39): risks and issues, proposals from alerts, and the decisions register. */
export function RisksScreen({ code, risks: initialRisks, decisions: initialDecisions, members, alerts, today, api: given }: RisksScreenProps) {
  // One API per screen: the simulated one keeps its state while the screen lives.
  const [fallbackApi] = useState(() => given ?? risksApiFor(code));
  const api = given ?? fallbackApi;
  const [day] = useState(() => today ?? localToday());
  const [risks, setRisks] = useState(initialRisks);
  const [decisions, setDecisions] = useState(initialDecisions);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // Opening an item from the table (or a link) moves the focus to its detail.
  const [focusRequest, setFocusRequest] = useState(0);
  const detailRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (focusRequest > 0) detailRef.current?.focus();
  }, [focusRequest]);

  const selected = risks.find((r) => r.id === selectedId) ?? null;

  function open(id: string) {
    setSelectedId(id);
    setFocusRequest((n) => n + 1);
  }

  function replace(updated: Risk) {
    setRisks((list) => (list.some((r) => r.id === updated.id) ? list.map((r) => (r.id === updated.id ? updated : r)) : [...list, updated]));
  }

  async function changed(updated: Risk, action?: RiskAction) {
    replace(updated);
    // «Ha ocurrido» creates the linked issue on the server: the register is read again to show it.
    if (action === "occur") {
      try {
        setRisks(await api.list(code));
      } catch {
        // The closed risk is already shown; the issue will appear on the next load.
      }
    }
  }

  function recorded(decision: Decision) {
    setDecisions((list) => [
      ...list.map((d) =>
        d.id === decision.supersedes ? { ...d, superseded_by: decision.id, permissions: { ...d.permissions, can_supersede: false } } : d,
      ),
      decision,
    ]);
  }

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Panel
        title="Riesgos e incidencias"
        description="Un riesgo aún no ha ocurrido; una incidencia, sí. Abre la descripción para ver el detalle y actuar."
      >
        <RiskTable risks={risks} members={members} selectedId={selectedId} onOpen={open} />
      </Panel>

      {selected ? (
        <RiskDetail
          key={selected.id}
          ref={detailRef}
          risk={selected}
          members={members}
          linkedIssue={risks.find((r) => r.id === selected.issue_id) ?? null}
          originRisk={risks.find((r) => r.id === selected.from_risk_id) ?? null}
          onOpen={open}
          edit={(changes) => api.edit(code, selected.id, changes)}
          transition={(input) => api.transition(code, selected.id, input)}
          onChanged={changed}
        />
      ) : null}

      <Panel title="Nuevo riesgo o incidencia" description="Lo que registras aquí nace abierto, con su propietario.">
        <NewRiskForm
          members={members}
          create={(input) => api.create(code, input)}
          onCreated={(created) => {
            replace(created);
            setSelectedId(created.id);
          }}
        />
      </Panel>

      <Panel
        title="Alertas activas de la ficha"
        description="Una alerta solo propone un riesgo: una persona lo acepta o lo descarta en el detalle."
      >
        <ActiveAlerts
          alerts={alerts}
          risks={risks}
          propose={(alertCode) => api.proposeFromAlert(code, alertCode)}
          onProposed={(proposed) => {
            replace(proposed);
            // The «Proponer riesgo» just pressed becomes disabled: the focus goes to the new proposal instead.
            open(proposed.id);
          }}
        />
      </Panel>

      <Panel title="Decisiones" description="Qué se decidió, quién y cuándo.">
        <DecisionsRegister decisions={decisions} today={day} record={(input) => api.recordDecision(code, input)} onRecorded={recorded} />
      </Panel>
    </div>
  );
}
