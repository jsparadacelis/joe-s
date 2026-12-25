"use client";

import { useState, type ReactNode } from "react";
import { Panel } from "@/components/ui/Panel";
import { SheetBlock } from "@/components/project/sheet/SheetBlock";
import { PromotePanel } from "@/components/project/sheet/PromotePanel";
import { type ProjectSheet as ProjectSheetModel, type PromoteResult, type SheetUpdate } from "@/lib/sheet";
import type { ProposedPlan } from "@/lib/start";
import type { ProjectType, Scale } from "@/lib/plan-settings";

export interface ProjectSheetProps {
  sheet: ProjectSheetModel;
  /** Controls about the whole sheet (RGB-44: the PDF download), under the title. */
  actions?: ReactNode;
  /** Saves a partial update; replaceable in tests. */
  save?: (update: SheetUpdate) => Promise<ProjectSheetModel>;
  /** Loads the proposed plan of a type and scale; replaceable in tests. */
  loadPlan?: (projectType: ProjectType, scale: Scale) => Promise<ProposedPlan>;
  /** Promotes to Briefing and freezes the sheet; replaceable in tests. */
  promote?: () => Promise<PromoteResult>;
}

export function ProjectSheet({ sheet: initial, actions, save, loadPlan, promote }: ProjectSheetProps) {
  // The API answers every save with the whole sheet: it replaces this state.
  const [sheet, setSheet] = useState(initial);
  // A new sheet handed in by the parent replaces the one held here (adjusting state while rendering).
  const [seen, setSeen] = useState(initial);
  if (seen !== initial) {
    setSeen(initial);
    setSheet(initial);
  }
  // Once frozen (or promoted here) nobody edits; otherwise «Editar» follows the server's permission.
  const [promoted, setPromoted] = useState(false);
  const frozen = sheet.frozen_version !== null;
  const editable = sheet.permissions.can_edit && !frozen;
  return (
    <Panel title="Ficha del proyecto" description={
        editable
          ? "Edita cada bloque y guarda. Los campos obligatorios vacíos están marcados."
          : "Solo lectura. Los campos obligatorios vacíos están marcados."
      }>
      {actions}
      {frozen ? (
        <p className="rounded-base bg-surface-2 px-3 py-2 text-s font-medium">{`Ficha v${sheet.frozen_version} congelada · solo lectura`}</p>
      ) : null}
      {!frozen || promoted ? (
        <PromotePanel
          sheet={sheet}
          promote={promote}
          onPromoted={(result) => {
            setPromoted(true);
            setSheet(result.sheet);
          }}
        />
      ) : null}
      <div className="flex flex-col gap-3">
        {sheet.blocks.map((block) => (
          <SheetBlock
            key={block.block}
            block={block}
            code={sheet.code}
            editable={editable}
            frozen={frozen}
            save={save}
            onSaved={setSheet}
            loadPlan={loadPlan}
          />
        ))}
      </div>
    </Panel>
  );
}
