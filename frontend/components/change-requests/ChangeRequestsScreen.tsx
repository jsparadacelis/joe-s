"use client";

import { useEffect, useRef, useState } from "react";
import { ChangeRequestDetail } from "@/components/change-requests/ChangeRequestDetail";
import { ChangeRequestForm } from "@/components/change-requests/ChangeRequestForm";
import { ChangeRequestTable } from "@/components/change-requests/ChangeRequestTable";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import {
  changeRequestsApiFor,
  emptyChangeRequestForm,
  type ChangeRequest,
  type ChangeRequestForm as FormValues,
  type ChangeRequestsApi,
  type DeliverableOption,
} from "@/lib/change-requests";

export interface ChangeRequestsScreenProps {
  code: string;
  changeRequests: ChangeRequest[];
  /** The project's deliverables, to pick the affected documents. */
  deliverables: DeliverableOption[];
  /** Where changes are read and saved: simulated for the PRY-EJ samples, HTTP otherwise. */
  api?: ChangeRequestsApi;
}

/** «Cambios» tab of a project (RGB-38): the change register, the one-page form and the detail of a change. */
export function ChangeRequestsScreen({ code, changeRequests, deliverables, api: given }: ChangeRequestsScreenProps) {
  // One API per screen: the simulated one keeps its state while the screen lives.
  const [fallbackApi] = useState(() => given ?? changeRequestsApiFor(code));
  const api = given ?? fallbackApi;
  const [changes, setChanges] = useState(changeRequests);
  const [selected, setSelected] = useState<{ id: string; focusToken: number } | null>(null);
  const [creating, setCreating] = useState(false);
  const [emptyForm] = useState<FormValues>(emptyChangeRequestForm);
  const [status, setStatus] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const newButtonRef = useRef<HTMLButtonElement>(null);
  // Where the focus goes back once the detail or the new form is gone: a change's row, or «Nuevo cambio».
  const returnFocus = useRef<{ rowId: string } | "new" | null>(null);

  useEffect(() => {
    const target = returnFocus.current;
    if (!target) return;
    returnFocus.current = null;
    if (target === "new") newButtonRef.current?.focus();
    else listRef.current?.querySelector<HTMLElement>(`[data-change-id="${CSS.escape(target.rowId)}"]`)?.focus();
  });

  const replace = (updated: ChangeRequest) => setChanges((previous) => previous.map((c) => (c.id === updated.id ? updated : c)));
  const current = selected ? changes.find((c) => c.id === selected.id) ?? null : null;

  return (
    <>
      <Panel title="Registro de cambios" description="Cambios propuestos al proyecto, su análisis y la decisión del promotor.">
        {status ? (
          <div role="status" className="rounded-base bg-ok-soft px-3 py-2.5 text-s text-ok">
            {status}
          </div>
        ) : null}
        {creating ? null : (
          <div>
            <Button
              ref={newButtonRef}
              variant="primary"
              onClick={() => {
                setStatus(null);
                setCreating(true);
              }}
            >
              Nuevo cambio
            </Button>
          </div>
        )}
        <div ref={listRef} className="min-w-0">
          <ChangeRequestTable
            changeRequests={changes}
            selectedId={current?.id ?? null}
            onOpen={(change) => setSelected((previous) => ({ id: change.id, focusToken: (previous?.focusToken ?? 0) + 1 }))}
          />
        </div>
      </Panel>

      {creating ? (
        <Panel title="Nuevo cambio" description="Rellena el cambio en una sola página. El impacto se describe por área.">
          <ChangeRequestForm
            mode="create"
            label="Nuevo cambio"
            initial={emptyForm}
            deliverables={deliverables}
            save={(form) => api.create(code, form as FormValues)}
            onSaved={(created) => {
              setChanges((previous) => [...previous, created]);
              setCreating(false);
              setStatus("Cambio registrado");
              setSelected((previous) => ({ id: created.id, focusToken: (previous?.focusToken ?? 0) + 1 }));
            }}
            onCancel={() => {
              returnFocus.current = "new";
              setCreating(false);
            }}
          />
        </Panel>
      ) : null}

      {current ? (
        <ChangeRequestDetail
          key={current.id}
          code={code}
          change={current}
          deliverables={deliverables}
          api={api}
          focusToken={selected?.focusToken}
          onUpdated={replace}
          onClose={() => {
            returnFocus.current = { rowId: current.id };
            setSelected(null);
          }}
        />
      ) : null}
    </>
  );
}
