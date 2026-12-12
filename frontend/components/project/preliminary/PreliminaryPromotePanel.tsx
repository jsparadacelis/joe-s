"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/Button";
import { RequirementChecklist } from "@/components/ui/RequirementChecklist";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { HoldControl } from "@/components/project/HoldControl";
import { ApiError } from "@/lib/api";
import { PHASES } from "@/lib/phases";
import { PACKAGE_FIELD_LABELS, promotePreliminaryPackage, type PreliminaryPackage, type PromotePreliminaryResult } from "@/lib/preliminary";
import { isSampleProject } from "@/lib/projects";

export interface PreliminaryPromotePanelProps {
  preliminaryPackage: PreliminaryPackage;
  /** Promotes the project and freezes the package; replaceable in tests. */
  promote?: () => Promise<PromotePreliminaryResult>;
  /** Called once on success; the parent swaps in the frozen package. */
  onPromoted?: (result: PromotePreliminaryResult) => void;
}

type FocusTarget = "confirm" | "alert" | "promote" | "status";

const UNEXPECTED_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo.";
const TARGET_PHASE = PHASES[4];
const PROMOTE_LABEL = `Promover a ${TARGET_PHASE.id} · ${TARGET_PHASE.name}`;
const REGION = `Promoción a ${TARGET_PHASE.name}`;
const SECTION = "flex flex-col gap-3 rounded-base border border-hair p-3.5";
const OK_NOTICE = "rounded-base bg-ok-soft px-3 py-2.5 text-s text-ok focus-visible:outline-2 focus-visible:outline-point";
const ALERT = "rounded-base bg-bad-soft px-3 py-2.5 text-s text-bad focus-visible:outline-2 focus-visible:outline-point";

/** Phase 3 → 4: the checklist of the package, the promote button with its reason and the confirmation. */
export function PreliminaryPromotePanel({ preliminaryPackage: pkg, promote, onPromoted }: PreliminaryPromotePanelProps) {
  const reasonId = useId();
  const router = useRouter();
  // The package on screen is out of date (the project already left phase 3): only reloading makes sense.
  const [stale, setStale] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | string | null>(null);
  const [promoted, setPromoted] = useState<PromotePreliminaryResult | null>(null);
  const submitting = useRef(false);
  const pending = useRef<FocusTarget | null>(null);
  const promoteRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const statusRef = useRef<HTMLDivElement>(null);

  // Focus moves after the render that creates (or re-enables) the target.
  useEffect(() => {
    const target = pending.current;
    if (!target || busy) return;
    pending.current = null;
    const elements = { confirm: confirmRef.current, alert: alertRef.current, promote: promoteRef.current, status: statusRef.current };
    elements[target]?.focus();
  });

  if (promoted) {
    return (
      <section aria-label={REGION} className={`${SECTION} items-start`}>
        <div ref={statusRef} role="status" tabIndex={-1} className={OK_NOTICE}>
          {`El paquete de anteproyecto v${promoted.frozen_version} quedó congelado y el proyecto pasó a ${TARGET_PHASE.name}`}
        </div>
        <ButtonLink href={`/projects/${encodeURIComponent(pkg.code)}/phase/${promoted.current_phase}`}>{`Ir a ${TARGET_PHASE.name}`}</ButtonLink>
      </section>
    );
  }
  if (pkg.frozen_version !== null) return null;

  const doPromote = promote ?? (() => promotePreliminaryPackage(pkg.code));
  const { completeness } = pkg;
  const requirements = [
    { label: PACKAGE_FIELD_LABELS.alternatives, met: completeness.alternatives_studied },
    { label: PACKAGE_FIELD_LABELS.target_cost, met: completeness.target_cost_set },
    { label: PACKAGE_FIELD_LABELS.materiality_links, met: completeness.materiality_links_added },
    { label: PACKAGE_FIELD_LABELS.client_approval, met: completeness.client_approval_recorded },
  ];
  const missingCount = requirements.filter((r) => !r.met).length;
  const reason = pkg.permissions.can_promote
    ? null
    : missingCount > 0
      ? missingCount === 1
        ? "Falta 1 requisito"
        : `Faltan ${missingCount} requisitos`
      : "Solo el director de proyecto de este proyecto puede promover";

  function close() {
    setConfirming(false);
    setError(null);
    pending.current = "promote";
  }

  async function confirm() {
    if (submitting.current) return;
    submitting.current = true;
    setError(null);
    setBusy(true);
    try {
      const result = await doPromote();
      setPromoted(result);
      setConfirming(false);
      pending.current = "status";
      onPromoted?.(result);
      // Server components (header, timeline) still show phase 3 until they are fetched again.
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "package_not_editable") {
        setStale(true);
        setConfirming(false);
      }
      setError(caught instanceof ApiError ? caught : UNEXPECTED_MESSAGE);
      pending.current = "alert";
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const errorMessage = typeof error === "string" ? error : error?.message;
  const errorMissing = typeof error === "object" && error !== null ? error.missing : undefined;
  const alert = errorMessage ? (
    <div ref={alertRef} role="alert" tabIndex={-1} className={ALERT}>
      <p>{errorMessage}</p>
      {errorMissing && errorMissing.length > 0 ? (
        <ul className="mt-1 list-disc pl-5">
          {errorMissing.map((label) => (
            <li key={label}>{label}</li>
          ))}
        </ul>
      ) : null}
    </div>
  ) : null;

  if (stale) {
    return (
      <section aria-label={REGION} className={`${SECTION} items-start`}>
        {alert}
        <Button variant="primary" onClick={() => router.refresh()}>
          Recargar
        </Button>
      </section>
    );
  }

  return (
    <section aria-label={REGION} className={SECTION}>
      {/* Design system «Noche»: checklist on the left; count, actions and reason together on the right. */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <RequirementChecklist items={requirements} target={`${TARGET_PHASE.id} · ${TARGET_PHASE.name}`} />
        <div role="group" aria-label="Acciones de promoción" className="flex flex-col items-start gap-3 lg:border-l lg:border-hair lg:pl-5">
          <Button
            ref={promoteRef}
            variant="primary"
            disabled={!pkg.permissions.can_promote || busy}
            aria-describedby={reason ? reasonId : undefined}
            onClick={() => {
              setConfirming(true);
              pending.current = "confirm";
            }}
          >
            {PROMOTE_LABEL}
          </Button>
          {reason ? (
            <p id={reasonId} className="text-s text-muted">
              {reason}
            </p>
          ) : null}
          {/* The samples have no hold API: retaining is offered only for real projects, as in phases 1 and 2. */}
          {isSampleProject(pkg.code) ? null : <HoldControl code={pkg.code} disabled={busy} />}
          <p className="text-xs text-muted">Promover es una decisión de la persona; solo el director de proyecto puede tomarla.</p>
        </div>
      </div>
      {confirming ? (
        <div
          role="group"
          aria-label="Confirmar promoción"
          onKeyDown={(event) => {
            if (event.key === "Escape" && !busy) close();
          }}
          className="flex flex-col gap-3 rounded-base bg-surface-2 p-3.5"
        >
          <p className="text-s">{`Al promover a ${TARGET_PHASE.id} · ${TARGET_PHASE.name}, el paquete de anteproyecto quedará congelado como versión 1 y no se podrá editar.`}</p>
          {alert}
          <div className="flex gap-3">
            <Button ref={confirmRef} variant="primary" disabled={busy} onClick={() => void confirm()}>
              {busy ? "Promoviendo…" : "Confirmar promoción"}
            </Button>
            <Button disabled={busy} onClick={close}>
              Cancelar
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
