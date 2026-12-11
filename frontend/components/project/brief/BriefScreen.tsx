"use client";

import { useEffect, useRef, useState } from "react";
import { BriefForm } from "@/components/project/brief/BriefForm";
import { BriefPromotePanel } from "@/components/project/brief/BriefPromotePanel";
import { TechnicalDataSnapshot } from "@/components/project/brief/TechnicalDataSnapshot";
import { useTechnicalDataVersion } from "@/components/project/technical-data/TechnicalDataSync";
import { Panel } from "@/components/ui/Panel";
import { getBrief, type Brief, type BriefUpdate, type PromoteBriefResult } from "@/lib/brief";

export interface BriefScreenProps {
  brief: Brief;
  /** Saves the changed fields; replaceable in tests. */
  save?: (update: BriefUpdate) => Promise<Brief>;
  /** Promotes to Anteproyecto and freezes the brief; replaceable in tests. */
  promote?: () => Promise<PromoteBriefResult>;
  /** Fetches the brief again after the technical data change; replaceable in tests. */
  reload?: () => Promise<Brief>;
}

/** What the server recalculates when the technical data change; the fields being typed are left alone. */
type ServerView = Pick<Brief, "completeness" | "permissions" | "technical_data">;

/** Brief of phase 2 (RGB-32b): editable draft and promotion, or the frozen version 1 in read-only. */
export function BriefScreen({ brief: initial, save, promote, reload }: BriefScreenProps) {
  // The API answers every save with the whole brief: it replaces this state.
  const [brief, setBrief] = useState(initial);
  // A new brief handed in by the parent replaces the one held here (adjusting state while rendering).
  const [seen, setSeen] = useState(initial);
  // Completeness and permissions fetched again after a change of the technical data (RGB-32 audit fix).
  const [serverView, setServerView] = useState<ServerView | null>(null);
  if (seen !== initial) {
    setSeen(initial);
    setBrief(initial);
    setServerView(null);
  }
  const [promoted, setPromoted] = useState(false);
  const frozen = brief.frozen_version !== null;

  const technicalDataVersion = useTechnicalDataVersion();
  const code = brief.code;
  const reloadRef = useRef(reload);
  // Keep the latest fetcher without re-running the effect below (the version is what triggers the reload).
  useEffect(() => {
    reloadRef.current = reload;
  }, [reload]);
  useEffect(() => {
    if (technicalDataVersion === 0 || frozen) return;
    let cancelled = false;
    (reloadRef.current ?? (() => getBrief(code)))()
      .then((fresh) => {
        if (cancelled) return;
        setServerView({ completeness: fresh.completeness, permissions: fresh.permissions, technical_data: fresh.technical_data });
      })
      // A failed reload leaves the panel as it was; the next change or a reload will try again.
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [technicalDataVersion, frozen, code]);

  const shown = serverView && !frozen ? { ...brief, ...serverView } : brief;
  return (
    <Panel
      title="Brief"
      description={
        brief.permissions.can_edit
          ? "Redacta el brief y guarda. Los campos obligatorios están marcados."
          : "Solo lectura."
      }
    >
      {frozen ? (
        <p className="rounded-base bg-surface-2 px-3 py-2 text-s font-medium">{`Brief v${brief.frozen_version} congelado · solo lectura`}</p>
      ) : null}
      {!frozen || promoted ? (
        <BriefPromotePanel
          brief={shown}
          promote={promote}
          onPromoted={(result) => {
            setPromoted(true);
            setBrief(result.brief);
            setServerView(null);
          }}
        />
      ) : null}
      <BriefForm
        brief={brief}
        save={save}
        onSaved={(saved) => {
          setBrief(saved);
          setServerView(null);
        }}
      />
      {frozen ? <TechnicalDataSnapshot technicalData={brief.technical_data} /> : null}
    </Panel>
  );
}
