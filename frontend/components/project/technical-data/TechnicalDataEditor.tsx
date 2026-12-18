"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Panel";
import { ApiError } from "@/lib/api";
import { normalizeCadastralReference, sameCadastralReference, validateCadastralReference } from "@/lib/cadastral-reference";
import type { Alert } from "@/lib/alerts-api";
import { calculateCapacity } from "@/lib/capacity";
import type { CapacityAnswer } from "@/lib/capacity-api";
import { isSampleProject } from "@/lib/projects";
import {
  DEFINITIONS,
  DATA_GROUPS,
  countEdited,
  countEmpty,
  countPending,
  hasTechnicalData,
  unfilledAfterQuery,
  type TechnicalDatum,
  type TechnicalData,
} from "@/lib/technical-data";
import { SOURCE_LABELS, technicalDataApiFor, type TechnicalDataApi } from "@/lib/technical-data-api";
import type { PhaseMode } from "@/lib/phases";
import { AlertsPanel } from "./AlertsPanel";
import { CapacityPanel } from "./CapacityPanel";
import { GroupPanel } from "./GroupPanel";
import { useTechnicalDataChanged } from "./TechnicalDataSync";
import { VerificationSummary } from "./VerificationSummary";

export type TechnicalDataEditorProps = {
  projectCode: string;
  /** Prefill of the reference; when empty, the reference of the loaded sheet is used. */
  cadastralReference: string;
  /** `undefined`: the editor loads the sheet from the API; `null` or data: used as given, nothing is loaded. */
  initial?: TechnicalData | null;
  mode: PhaseMode;
  /** Cadastral reference of the project sheet; when given, a different reference in use is pointed out (not blocked). */
  sheetReference?: string;
  /** By default, the API of the project (the sample one for the fictitious projects). */
  api?: TechnicalDataApi;
};

type Notice = { kind: "reference" | "error"; message: string; manualRoute: boolean };

const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const FAILURE_NOTICE = "No se pudo consultar. Puedes introducir los datos manualmente.";
const SAVE_FAILURE = "No se pudo guardar. Inténtalo de nuevo.";
const NO_AUTHORITY_OR_PHASE = new Set([403, 409]);
const LABELS = new Map(DEFINITIONS.map((d) => [d.id, d.label]));
const DESCRIPTIONS: Record<PhaseMode, string> = {
  edit: "Todos editables. Un dato cambiado conserva su valor de origen, y cada dato se puede marcar como verificado.",
  "read-only": "Solo lectura: la fase está cerrada o no tienes permiso para cambiarlos. Un dato cambiado conserva su valor de origen.",
  preview: "Vista previa: se podrán editar cuando el proyecto llegue a esta fase.",
};

function readableDate(iso: string): string {
  const [a, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${a}`;
}

/** Empty template for the manual path: no datum has an origin, so nothing is marked as edited. */
function emptyData(): TechnicalDatum[] {
  return DEFINITIONS.map((d) => ({ id: d.id, value: "", original: null, verified: false, edited: false }));
}

const byGroup = DATA_GROUPS.map((group) => ({ group, definitions: DEFINITIONS.filter((d) => d.group === group.id) }));

function withoutKey(errors: Record<string, string>, id: string): Record<string, string> {
  if (!(id in errors)) return errors;
  const next = { ...errors };
  delete next[id];
  return next;
}

/** A button disabled during its request drops the focus: once the request ends and it is enabled again, focus it. */
function giveFocusBack(ref: { current: HTMLButtonElement | null }) {
  requestAnimationFrame(() => ref.current?.focus());
}

const replaceDatum = (data: TechnicalDatum[], datum: TechnicalDatum) => data.map((d) => (d.id === datum.id ? datum : d));

export function TechnicalDataEditor({ projectCode, cadastralReference, initial, mode, sheetReference = "", api }: TechnicalDataEditorProps) {
  const referenceId = useId();
  const client = useMemo(() => api ?? technicalDataApiFor(projectCode), [api, projectCode]);
  const [needsLoad] = useState(initial === undefined);

  const [loading, setLoading] = useState(needsLoad);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reference, setReference] = useState(cadastralReference || initial?.cadastralReference || "");
  const [data, setData] = useState<TechnicalDatum[] | null>(initial && hasTechnicalData(initial) ? initial.data : null);
  const [queriedOn, setQueriedOn] = useState<string | null>(initial?.queriedOn ?? null);
  // Reference of the last saved query (it may not be the one in the field).
  const [queriedReference, setQueriedReference] = useState(initial?.cadastralReference ?? "");

  const [saving, setSaving] = useState<ReadonlySet<string>>(new Set());
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [querying, setQuerying] = useState(false);
  const [verifyingAll, setVerifyingAll] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [unmapped, setUnmapped] = useState<string[]>([]);
  const [unavailable, setUnavailable] = useState<string[]>([]);
  // Alerts and capacity come from the server and are read again after every change to the sheet.
  const [serverVersion, setServerVersion] = useState(0);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [alertsFailed, setAlertsFailed] = useState(false);
  const [serverCapacity, setServerCapacity] = useState<CapacityAnswer | null>(null);
  const [capacityFailed, setCapacityFailed] = useState(false);
  // 403/409: the server will not accept changes, so the screen stops offering them.
  const [locked, setLocked] = useState(false);
  const noticeRef = useRef<HTMLDivElement>(null);
  const queryButtonRef = useRef<HTMLButtonElement>(null);
  const markAllRef = useRef<HTMLButtonElement>(null);
  const technicalDataChanged = useTechnicalDataChanged();

  const editable = mode === "edit" && !locked;
  const busy = saving.size > 0 || querying || verifyingAll;

  useEffect(() => {
    if (!needsLoad) return;
    let cancelled = false;
    client
      .load(projectCode)
      .then((sheet) => {
        if (cancelled) return;
        setData(hasTechnicalData(sheet) ? sheet.data : null);
        setQueriedOn(sheet.queriedOn);
        setQueriedReference(sheet.cadastralReference);
        setReference((current) => current || sheet.cadastralReference);
        setLoading(false);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setLoadError(error instanceof ApiError ? error.message : "No se pudieron cargar los datos técnicos.");
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [needsLoad, client, projectCode]);

  const hasData = data !== null;
  const sample = isSampleProject(projectCode);

  useEffect(() => {
    if (!hasData) return;
    let cancelled = false;
    client
      .alerts(projectCode)
      .then((result) => {
        if (cancelled) return;
        setAlerts(result);
        setAlertsFailed(false);
      })
      .catch(() => {
        if (cancelled) return;
        setAlerts([]);
        setAlertsFailed(true);
      });
    if (!sample) {
      client
        .capacity(projectCode)
        .then((result) => {
          if (cancelled) return;
          setServerCapacity(result);
          setCapacityFailed(false);
        })
        .catch(() => {
          if (cancelled) return;
          setServerCapacity(null);
          setCapacityFailed(true);
        });
    }
    return () => {
      cancelled = true;
    };
  }, [hasData, sample, serverVersion, client, projectCode]);

  // After every change the server accepted: alerts and capacity are read again, and the brief is told.
  const reloadServerData = useCallback(() => {
    setServerVersion((n) => n + 1);
    technicalDataChanged();
  }, [technicalDataChanged]);

  // A new general error takes the focus so it is announced and reachable.
  useEffect(() => {
    if (notice?.kind === "error") noticeRef.current?.focus();
  }, [notice]);

  /** Shows a failure that is not about one datum; 403 and 409 also leave the screen read-only. */
  const failGeneral = useCallback((error: unknown, fallback: string, manualRoute: boolean) => {
    if (error instanceof ApiError) {
      if (NO_AUTHORITY_OR_PHASE.has(error.status)) setLocked(true);
      setNotice({ kind: "error", message: error.message, manualRoute: manualRoute && error.status === 503 });
    } else {
      setNotice({ kind: "error", message: fallback, manualRoute });
    }
  }, []);

  /** After the slope changes the server derives its type: read the sheet again and paint only that datum. */
  const syncDerivedSlopeType = useCallback(async () => {
    try {
      const sheet = await client.load(projectCode);
      const slopeType = sheet.data.find((d) => d.id === "slopeType");
      if (slopeType) setData((prev) => (prev ? replaceDatum(prev, slopeType) : prev));
    } catch {
      // The slope is already saved; the derived type will show on the next load.
    }
  }, [client, projectCode]);

  /** Runs a request about one datum and paints the datum the server returns. */
  const runDatum = useCallback(
    async (id: string, operation: () => Promise<TechnicalDatum>, reloadSlopeType = false): Promise<boolean> => {
      setNotice(null);
      setRowErrors((prev) => withoutKey(prev, id));
      setSaving((prev) => new Set(prev).add(id));
      try {
        const datum = await operation();
        setData((prev) => (prev ? replaceDatum(prev, datum) : prev));
        if (reloadSlopeType && id === "slope") await syncDerivedSlopeType();
        reloadServerData();
        return true;
      } catch (error) {
        if (error instanceof ApiError && (NO_AUTHORITY_OR_PHASE.has(error.status) || error.status === 404)) {
          failGeneral(error, SAVE_FAILURE, false);
        } else {
          setRowErrors((prev) => ({ ...prev, [id]: error instanceof ApiError ? error.message : SAVE_FAILURE }));
        }
        return false;
      } finally {
        setSaving((prev) => {
          const next = new Set(prev);
          next.delete(id);
          return next;
        });
      }
    },
    [failGeneral, reloadServerData, syncDerivedSlopeType],
  );

  const onValueChange = useCallback(
    (id: string, value: string) => runDatum(id, () => client.edit(projectCode, id, value), true),
    [runDatum, client, projectCode],
  );
  const onVerify = useCallback((id: string) => void runDatum(id, () => client.verify(projectCode, id)), [runDatum, client, projectCode]);
  const onRestore = useCallback(
    (id: string) => void runDatum(id, () => client.restore(projectCode, id), true),
    [runDatum, client, projectCode],
  );
  const onEditStart = useCallback((id: string) => {
    setRowErrors((prev) => withoutKey(prev, id));
  }, []);

  async function markAll() {
    if (!editable || busy) return;
    setNotice(null);
    const hadFocus = document.activeElement === markAllRef.current;
    setVerifyingAll(true);
    try {
      const sheet = await client.verifyAll(projectCode);
      setData(sheet.data);
      reloadServerData();
    } catch (error) {
      failGeneral(error, SAVE_FAILURE, false);
    } finally {
      setVerifyingAll(false);
      if (hadFocus) giveFocusBack(markAllRef);
    }
  }

  async function requestData() {
    if (!editable || busy) return;
    const checked = validateCadastralReference(reference);
    if (!checked.valid) {
      setNotice({ kind: "reference", message: checked.message, manualRoute: false });
      return;
    }
    setNotice(null);
    setUnmapped([]);
    setUnavailable([]);
    const hadFocus = document.activeElement === queryButtonRef.current;
    setQuerying(true);
    try {
      const result = await client.refresh(projectCode, checked.value);
      setData(result.data);
      setQueriedOn(result.queriedOn);
      setQueriedReference(result.cadastralReference);
      setUnmapped(result.unmapped);
      setUnavailable(result.unavailable ?? []);
      reloadServerData();
    } catch (error) {
      failGeneral(error, FAILURE_NOTICE, true);
    } finally {
      setQuerying(false);
      if (hadFocus) giveFocusBack(queryButtonRef);
    }
  }

  function manualEntry() {
    setData(emptyData());
    setQueriedOn(null);
    setNotice(null);
    setUnavailable([]);
  }

  const byId = useMemo(() => (data ? new Map(data.map((d) => [d.id, d])) : null), [data]);
  // The fictitious projects have no server: their capacity is calculated here.
  const localCapacity = useMemo(() => (sample && data ? calculateCapacity(data) : null), [sample, data]);

  if (loading) {
    return (
      <Panel title="Datos técnicos del inmueble">
        <p role="status" className="text-s text-muted">
          Cargando datos técnicos…
        </p>
      </Panel>
    );
  }

  if (loadError) {
    return (
      <Panel title="Datos técnicos del inmueble">
        <Notice tone="bad">{loadError}</Notice>
      </Panel>
    );
  }

  if (!data && mode === "read-only") {
    return (
      <Panel title="Datos técnicos del inmueble">
        <p className="text-s text-muted">Sin datos técnicos registrados.</p>
      </Panel>
    );
  }

  // Derived from the data (not only from the last answer) so it is still there after a reload.
  const unfilled =
    data && queriedOn && editable
      ? [...new Set([...unfilledAfterQuery(data), ...unmapped.filter((id) => byId?.get(id)?.value === "")])]
      : [];
  const unmappedLabels = unfilled.map((id) => LABELS.get(id) ?? id);
  const sheetRef = normalizeCadastralReference(sheetReference);
  // Only a complete reference is compared: half-typed ones would flash the notice at every key.
  const fieldDiffers = sheetRef !== "" && validateCadastralReference(reference).valid && !sameCadastralReference(reference, sheetRef);
  const queryDiffers =
    sheetRef !== "" && data !== null && queriedOn !== null && queriedReference !== "" && !sameCadastralReference(queriedReference, sheetRef);
  const unavailableLabels = unavailable.map((id) => SOURCE_LABELS[id] ?? id);

  return (
    <Panel
      title="Datos técnicos del inmueble"
      description={DESCRIPTIONS[locked ? "read-only" : mode]}
    >
      <div className="flex flex-wrap items-end gap-2">
        {/* Design system «Noche»: the field takes the width of a cadastral reference, its button beside it. */}
        <div className="flex max-w-full flex-col gap-1.5">
          <label htmlFor={referenceId} className="text-s font-medium">
            Referencia catastral (de la ficha)
          </label>
          <input
            id={referenceId}
            type="text"
            maxLength={20}
            placeholder="20 caracteres"
            value={reference}
            disabled={!editable}
            aria-invalid={notice?.kind === "reference"}
            onChange={(e) => {
              setReference(e.target.value);
              if (notice?.kind === "reference") setNotice(null);
            }}
            className="w-[26ch] max-w-full rounded-base border border-control bg-surface px-3 py-2 font-mono text-m tracking-wide text-ink tabular-nums uppercase disabled:border-hair disabled:bg-surface-2 disabled:text-muted"
          />
        </div>
        <Button variant="primary" ref={queryButtonRef} disabled={!editable || busy} onClick={requestData}>
          {querying ? "Consultando…" : data ? "Volver a consultar" : "Obtener datos técnicos"}
        </Button>
      </div>

      {alertsFailed ? <p className="text-xs text-muted">No se pudieron cargar las alertas de los datos.</p> : null}
      {/* Conflicts that need a decision come first, above what the query returned. */}
      <AlertsPanel alerts={alerts} />

      <div aria-live="polite" className="flex max-w-3xl flex-col gap-2">
        {notice?.kind === "reference" ? <Notice tone="warn">{notice.message}</Notice> : null}
        {fieldDiffers ? (
          <Notice tone="warn">{`La referencia consultada no coincide con la de la ficha: ${sheetRef}.`}</Notice>
        ) : null}
        {queryDiffers && !fieldDiffers ? (
          <Notice tone="warn">{`Los datos se consultaron con la referencia ${normalizeCadastralReference(queriedReference)}, que no coincide con la de la ficha: ${sheetRef}.`}</Notice>
        ) : null}
        {notice?.kind === "error" ? (
          <Notice tone="bad" ref={noticeRef} tabIndex={-1}>
            <span className="flex flex-wrap items-center gap-3">
              {notice.message}
              {notice.manualRoute && !data ? (
                <Button size="sm" disabled={!editable} onClick={manualEntry}>
                  Introducir datos manualmente
                </Button>
              ) : null}
            </span>
          </Notice>
        ) : null}
        {unmappedLabels.length > 0 ? (
          <Notice tone="warn">
            <p>{`No se pudieron rellenar ${unmappedLabels.length} ${unmappedLabels.length === 1 ? "dato" : "datos"}. Introdúcelos a mano.`}</p>
            <ul aria-label="Datos sin rellenar" className="mt-2 flex flex-wrap gap-1.5">
              {unmappedLabels.map((label) => (
                <li key={label} className="rounded-base bg-surface px-2 py-1 text-xs font-semibold text-ink">
                  {label}
                </li>
              ))}
            </ul>
          </Notice>
        ) : null}
        {unavailableLabels.length > 0 ? (
          <Notice tone="warn">{`No se pudo consultar: ${unavailableLabels.join(" · ")}. Se conservan los datos que ya había; introdúcelos a mano.`}</Notice>
        ) : null}
        {data && queriedOn ? (
          <p className="text-xs text-muted">
            Consultado el {readableDate(queriedOn)} a través del servidor. Volver a consultar sustituye los datos de
            origen y conserva los manuales.
          </p>
        ) : null}
      </div>

      {data && byId ? (
        <>
          <VerificationSummary
            pending={countPending(data)}
            empty={countEmpty(data)}
            edited={countEdited(data)}
            disabled={!editable || busy}
            verifying={verifyingAll}
            onMarkAll={markAll}
            buttonRef={markAllRef}
          />
          <div className="grid grid-cols-2 items-start gap-4">
            {byGroup.map(({ group, definitions }) => (
              <GroupPanel
                key={group.id}
                group={group}
                definitions={definitions}
                data={byId}
                disabled={!editable || querying || verifyingAll}
                saving={saving}
                errors={rowErrors}
                onValueChange={onValueChange}
                onVerify={onVerify}
                onRestore={onRestore}
                onEditStart={onEditStart}
              />
            ))}
            {sample ? (
              <CapacityPanel capacity={localCapacity} />
            ) : (
              <CapacityPanel
                capacity={serverCapacity?.capacity ?? null}
                missing={serverCapacity?.missing}
                loading={serverCapacity === null && !capacityFailed}
                failed={capacityFailed}
              />
            )}
          </div>
        </>
      ) : null}
    </Panel>
  );
}
