"use client";

import { useState } from "react";
import { DeliverableDetail } from "@/components/deliverables/DeliverableDetail";
import { DeliverableTable } from "@/components/deliverables/DeliverableTable";
import { NewDeliverableForm } from "@/components/deliverables/NewDeliverableForm";
import { Panel } from "@/components/ui/Panel";
import {
  deliverablesApiFor,
  type Deliverable,
  type DeliverableAction,
  type DeliverableCreate,
  type DeliverableEdit,
  type DeliverablesApi,
} from "@/lib/deliverables";

export interface DeliverablesScreenProps {
  code: string;
  /** The project's current phase; the server assigns it to new deliverables. */
  currentPhase: number;
  /** The list read by the server (HTTP or the simulated API of the samples). */
  deliverables: readonly Deliverable[];
  /** Where the documents are read and written: simulated for the PRY-EJ samples, HTTP otherwise. */
  api?: DeliverablesApi;
}

/** The project's deliverables (RGB-36): table, creation and detail with the server's permissions. */
export function DeliverablesScreen({ code, currentPhase, deliverables: initial, api: given }: DeliverablesScreenProps) {
  // One API per screen: the simulated one keeps its state while the screen lives.
  const [fallbackApi] = useState(() => deliverablesApiFor(code));
  const api = given ?? fallbackApi;
  const [deliverables, setDeliverables] = useState<readonly Deliverable[]>(initial);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // Bumped when the person opens a document from the table, so the detail takes the focus; a creation keeps it on
  // the form's notice.
  const [focusKey, setFocusKey] = useState<number | null>(null);

  function open(deliverable: Deliverable) {
    setSelectedId(deliverable.id);
    setFocusKey((previous) => (previous ?? 0) + 1);
  }

  function opened(deliverable: Deliverable) {
    setFocusKey(null);
    setSelectedId(deliverable.id);
  }

  function replace(updated: Deliverable) {
    setDeliverables((previous) => previous.map((deliverable) => (deliverable.id === updated.id ? updated : deliverable)));
  }

  async function create(input: DeliverableCreate): Promise<Deliverable> {
    const created = await api.create(code, input);
    setDeliverables((previous) => [...previous, created]);
    return created;
  }

  const selected = deliverables.find((deliverable) => deliverable.id === selectedId) ?? null;

  return (
    <div className="flex flex-col gap-5">
      <Panel
        title="Entregables"
        description="Documentos de trabajo del proyecto, con su estado documental y el enlace a la carpeta oficial."
      >
        <DeliverableTable deliverables={deliverables} onOpen={open} />
      </Panel>
      <NewDeliverableForm currentPhase={currentPhase} create={create} onCreated={opened} />
      {selected ? (
        <DeliverableDetail
          key={selected.id}
          deliverable={selected}
          edit={(changes: DeliverableEdit) => api.edit(code, selected.id, changes)}
          transition={(action: DeliverableAction) => api.transition(code, selected.id, action)}
          onChanged={replace}
          focusKey={focusKey}
        />
      ) : null}
    </div>
  );
}
