"use client";

import { useState } from "react";
import { PreliminaryForm } from "@/components/project/preliminary/PreliminaryForm";
import { PreliminaryPromotePanel } from "@/components/project/preliminary/PreliminaryPromotePanel";
import { Panel } from "@/components/ui/Panel";
import { preliminaryApiFor, type PreliminaryApi, type PreliminaryPackage } from "@/lib/preliminary";

export interface PreliminaryScreenProps {
  preliminaryPackage: PreliminaryPackage;
  /** Where the package is read, saved and promoted: simulated for the PRY-EJ samples, HTTP otherwise. */
  api?: PreliminaryApi;
}

/** What the server recalculates after a save; the form keeps what it is showing. */
type ServerView = Pick<PreliminaryPackage, "completeness" | "permissions">;

/** Preliminary package of phase 3 (RGB-35): editable draft and promotion, or the frozen version 1 in read-only. */
export function PreliminaryScreen({ preliminaryPackage: initial, api: given }: PreliminaryScreenProps) {
  // One API per screen: the simulated one keeps its state while the screen lives.
  const [fallbackApi] = useState(() => preliminaryApiFor(initial.code));
  const api = given ?? fallbackApi;
  // The API answers every save with the whole package: it replaces this state.
  const [pkg, setPkg] = useState(initial);
  // A new package handed in by the parent replaces the one held here (adjusting state while rendering).
  const [seen, setSeen] = useState(initial);
  // Checklist and permissions fetched again from the server after each save.
  const [serverView, setServerView] = useState<ServerView | null>(null);
  if (seen !== initial) {
    setSeen(initial);
    setPkg(initial);
    setServerView(null);
  }
  const [promoted, setPromoted] = useState(false);
  const frozen = pkg.frozen_version !== null;
  const code = pkg.code;

  function reload() {
    api
      .get(code)
      .then((fresh) => setServerView({ completeness: fresh.completeness, permissions: fresh.permissions }))
      // A failed reload leaves the checklist of the save; the next save will try again.
      .catch(() => {});
  }

  const shown = serverView && !frozen ? { ...pkg, ...serverView } : pkg;
  return (
    <Panel
      title="Paquete de anteproyecto"
      description={
        pkg.permissions.can_edit
          ? "Prepara el paquete y guarda. Los cuatro puntos son obligatorios para promover."
          : "Solo lectura."
      }
    >
      {frozen ? (
        <p className="rounded-base bg-surface-2 px-3 py-2 text-s font-medium">{`Paquete de anteproyecto v${pkg.frozen_version} congelado · solo lectura`}</p>
      ) : null}
      {!frozen || promoted ? (
        <PreliminaryPromotePanel
          preliminaryPackage={shown}
          promote={() => api.promote(code)}
          onPromoted={(result) => {
            setPromoted(true);
            setPkg(result.package);
            setServerView(null);
          }}
        />
      ) : null}
      <PreliminaryForm
        preliminaryPackage={pkg}
        save={(update) => api.save(code, update)}
        onSaved={(saved) => {
          setPkg(saved);
          setServerView(null);
          reload();
        }}
      />
    </Panel>
  );
}
