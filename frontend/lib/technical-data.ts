/**
 * Technical data of the property (RGB-29): types, definitions, pure functions and the fictitious sample data.
 * Real projects talk to the server through `lib/technical-data-api.ts` (RGB-51); the samples (`PRY-EJ-00N`) use the
 * sample data below. The front end never calls external services.
 */

import { validateCadastralReference } from "@/lib/cadastral-reference";

export type DataGroupId = "plot" | "conditions" | "planning";
export type DatumType = "text" | "number" | "list";
/** Same ids as the server's `Source` (`backend/app/technical_data/domain/catalog.py`). */
export type DatumSource = "catastro" | "inspire" | "open_meteo" | "ign" | "calculated" | "cte" | "ncse" | "pvgis" | "manual";

export interface DataGroup {
  id: DataGroupId;
  name: string;
  description: string;
}

export interface DatumDefinition {
  id: string;
  group: DataGroupId;
  label: string;
  type: DatumType;
  /** Where the catalog says the datum comes from (server id). */
  source: DatumSource;
  /** Detailed Spanish name of that origin. */
  origin: string;
  unit?: string;
  options?: readonly string[];
}

/** `original` null: manual datum (does not come from any query). */
export interface TechnicalDatum {
  id: string;
  value: string;
  original: string | null;
  verified: boolean;
  /** What the server says (RGB-28); when absent, `isEdited` derives it from `value` and `original`. */
  edited?: boolean;
  /** Where the server got the value from (`catastro`, `manual`...). */
  source?: string;
}

export interface TechnicalData {
  cadastralReference: string;
  /** ISO date yyyy-mm-dd. */
  queriedOn: string | null;
  data: TechnicalDatum[];
}

export const DATA_GROUPS: readonly DataGroup[] = [
  { id: "plot", name: "Parcela", description: "Catastro, INSPIRE y Open-Meteo" },
  { id: "conditions", name: "Condiciones técnicas", description: "Tablas del CTE y la NCSE-02, PVGIS" },
  { id: "planning", name: "Planeamiento", description: "Manual, desde la ficha urbanística del municipio" },
];

const USES = [
  "Residencial", "Industrial", "Oficinas", "Comercial", "Almacén y estacionamiento", "Ocio y hostelería",
  "Sanidad y beneficencia", "Cultural", "Deportivo", "Religioso", "Espectáculos", "Edificio singular", "Suelo sin edificar",
] as const;
const ZONES = ["α3", "A2", "A3", "A4", "B2", "B3", "B4", "C1", "C2", "C3", "C4", "D1", "D2", "D3", "E1"] as const;
// «< 0,04 g» and from 0,04 g to 0,24 g in steps of 0,01.
const ACCELERATIONS = [
  "< 0,04 g",
  ...Array.from({ length: 21 }, (_, i) => `0,${String(4 + i).padStart(2, "0")} g`),
] as const;
const SLOPE_TYPES = [
  "Llana (< 3 %)", "Suave (3–10 %)", "Moderada (10–20 %)", "Pronunciada (20–35 %)", "Muy pronunciada (> 35 %)",
] as const;

export const DEFINITIONS: readonly DatumDefinition[] = [
  { id: "address", group: "plot", label: "Dirección", type: "text", source: "catastro", origin: "Catastro" },
  { id: "municipality", group: "plot", label: "Municipio", type: "text", source: "catastro", origin: "Catastro" },
  { id: "propertyClass", group: "plot", label: "Clase", type: "list", source: "catastro", origin: "Catastro", options: ["Urbano", "Rústico"] },
  { id: "use", group: "plot", label: "Uso catastral", type: "list", source: "catastro", origin: "Catastro", options: USES },
  { id: "year", group: "plot", label: "Año de construcción", type: "number", source: "catastro", origin: "Catastro" },
  { id: "builtArea", group: "plot", label: "Superficie construida", type: "number", source: "catastro", origin: "Catastro", unit: "m²" },
  { id: "cadastralPlotArea", group: "plot", label: "Sup. de parcela (Catastro)", type: "number", source: "catastro", origin: "Catastro", unit: "m²" },
  { id: "polygonPlotArea", group: "plot", label: "Sup. de parcela (polígono)", type: "number", source: "inspire", origin: "INSPIRE · calculado", unit: "m²" },
  { id: "coords", group: "plot", label: "Coordenadas", type: "text", source: "catastro", origin: "Catastro (CPMRC)" },
  { id: "altitude", group: "plot", label: "Altitud", type: "number", source: "open_meteo", origin: "Open-Meteo", unit: "m" },
  { id: "slope", group: "plot", label: "Pendiente", type: "number", source: "ign", origin: "IGN", unit: "%" },
  { id: "slopeType", group: "plot", label: "Tipo de pendiente", type: "list", source: "calculated", origin: "Calculado", options: SLOPE_TYPES },
  { id: "climateZone", group: "conditions", label: "Zona climática", type: "list", source: "cte", origin: "CTE DB-HE · Anejo B", options: ZONES },
  { id: "seismicAcceleration", group: "conditions", label: "Aceleración sísmica básica", type: "list", source: "ncse", origin: "NCSE-02 · Anejo 1", options: ACCELERATIONS },
  { id: "kCoefficient", group: "conditions", label: "Coeficiente K", type: "list", source: "ncse", origin: "NCSE-02 · Anejo 1", options: ["1,0", "1,1", "1,2", "1,3"] },
  { id: "windZone", group: "conditions", label: "Zona de viento", type: "list", source: "cte", origin: "CTE DB-SE-AE", options: ["A", "B", "C"] },
  { id: "snowZone", group: "conditions", label: "Zona de clima invernal (nieve)", type: "list", source: "cte", origin: "CTE DB-SE-AE", options: ["1", "2", "3", "4", "5", "6", "7"] },
  { id: "pvProduction", group: "conditions", label: "Producción fotovoltaica", type: "number", source: "pvgis", origin: "PVGIS", unit: "kWh/kWp·año" },
  { id: "buildability", group: "planning", label: "Edificabilidad", type: "number", source: "manual", origin: "Manual", unit: "m²t/m²s" },
  { id: "maxOccupancy", group: "planning", label: "Ocupación máxima", type: "number", source: "manual", origin: "Manual", unit: "%" },
  { id: "maxHeight", group: "planning", label: "Altura máxima", type: "number", source: "manual", origin: "Manual", unit: "m" },
  { id: "floors", group: "planning", label: "Número de plantas", type: "list", source: "manual", origin: "Manual", options: ["PB", "PB+1", "PB+2", "PB+3", "PB+4", "PB+5"] },
  { id: "streetSetback", group: "planning", label: "Retranqueo a vial", type: "number", source: "manual", origin: "Manual", unit: "m" },
  { id: "boundarySetback", group: "planning", label: "Retranqueo a lindes", type: "number", source: "manual", origin: "Manual", unit: "m" },
  { id: "minPlot", group: "planning", label: "Parcela mínima", type: "number", source: "manual", origin: "Manual", unit: "m²" },
  { id: "calcArea", group: "planning", label: "Superficie de cálculo", type: "list", source: "manual", origin: "Manual", options: ["Catastral", "Polígono", "Topográfico"] },
];

// ---- Pure functions ----

export function isEdited(d: TechnicalDatum): boolean {
  if (d.edited !== undefined) return d.edited;
  return d.original !== null && d.value !== d.original;
}

/** The API always returns the whole catalog: true when it was queried or something in it has a value or is verified. */
export function hasTechnicalData(sheet: TechnicalData): boolean {
  return sheet.queriedOn !== null || sheet.data.some((d) => d.value !== "" || d.verified);
}

/** Data with a value still to verify; an empty datum has nothing to verify (see `countEmpty`). */
export function countPending(data: TechnicalDatum[]): number {
  return data.filter((d) => d.value !== "" && !d.verified).length;
}

export function countEmpty(data: TechnicalDatum[]): number {
  return data.filter((d) => d.value === "").length;
}

/** Spanish names of the server sources, for a datum whose source is not its catalog one. */
const SOURCE_NAMES: Readonly<Record<string, string>> = {
  catastro: "Catastro",
  inspire: "INSPIRE",
  open_meteo: "Open-Meteo",
  ign: "IGN",
  calculated: "Calculado",
  cte: "CTE",
  ncse: "NCSE-02",
  pvgis: "PVGIS",
  manual: "Manual",
};

/**
 * Origin shown for a datum: its real source when it differs from the catalog's (e.g. typed in by hand on a Catastro
 * field); the detailed catalog origin when it matches or when the datum has no source (the fictitious samples).
 */
export function originLabel(definition: DatumDefinition, datum: TechnicalDatum): string {
  if (!datum.source || datum.source === definition.source) return definition.origin;
  return SOURCE_NAMES[datum.source] ?? datum.source;
}

/** The slope is estimated from the terrain model (IGN 5 m, or the old ~90 m grid); its type is derived from it. */
const ESTIMATED = new Set(["slope", "slopeType"]);
/** Automatic slope sources: the current IGN relief and the legacy `calculated` rows (RGB-26). */
const AUTOMATIC_SLOPE_SOURCES = new Set(["ign", "calculated"]);

/**
 * True for a slope (or slope type) with a value taken as the automatic source gave it.
 * A slope type is only an estimate while the current slope is too (`slope`): a type derived from
 * a slope put in by hand is not an automatic estimate (RGB-28).
 */
export function isEstimate(definition: DatumDefinition, datum: TechnicalDatum, slope?: TechnicalDatum): boolean {
  if (!ESTIMATED.has(definition.id) || datum.value === "" || isEdited(datum)) return false;
  const cameFromSource = !datum.source || datum.source === definition.source || AUTOMATIC_SLOPE_SOURCES.has(datum.source);
  if (!cameFromSource) return false;
  if (definition.id === "slopeType") return slope !== undefined && isEstimate(SLOPE_DEFINITION, slope);
  return true;
}

const SLOPE_DEFINITION = DEFINITIONS.find((d) => d.id === "slope")!;

export const IGN_ESTIMATE_NOTE =
  "Estimación: pendiente media de la parcela con el modelo del terreno del IGN (5 m).";
export const LEGACY_ESTIMATE_NOTE =
  "Estimación antigua con una malla de unos 90 m. Vuelve a obtener los datos técnicos para actualizarla.";

/**
 * Explanation of an estimated slope (or slope type): the current IGN relief, or the legacy
 * `calculated` rows from the old ~90 m grid. `null` when the datum is not an automatic estimate.
 */
export function estimateNote(definition: DatumDefinition, datum: TechnicalDatum, slope?: TechnicalDatum): string | null {
  if (!isEstimate(definition, datum, slope)) return null;
  const source = definition.id === "slopeType" ? slope?.source : datum.source;
  return source === "calculated" ? LEGACY_ESTIMATE_NOTE : IGN_ESTIMATE_NOTE;
}

/**
 * The catalog category of a slope in %, with the same cuts as the server
 * (`backend/app/shared/domain/slope.py`): 3, 10 and 20 are lower limits and 35 % itself is still
 * «Pronunciada». Null for a blank, negative or non-numeric value.
 */
export function slopeTypeFor(slope: string): string | null {
  const normalized = slope.trim().replace(",", ".");
  if (normalized === "") return null;
  const pct = Number(normalized);
  if (!Number.isFinite(pct) || pct < 0) return null;
  if (pct < 3) return SLOPE_TYPES[0];
  if (pct < 10) return SLOPE_TYPES[1];
  if (pct < 20) return SLOPE_TYPES[2];
  if (pct <= 35) return SLOPE_TYPES[3];
  return SLOPE_TYPES[4];
}

/**
 * The sheet's data with its slope type derived again from the current slope, as the server does
 * after the slope changes. A slope type chosen by a person (edited, or manual with a value) is
 * kept, and a blank slope derives nothing (RGB-28, fictitious samples).
 */
export function withDerivedSlopeType(data: TechnicalDatum[]): TechnicalDatum[] {
  const slope = data.find((d) => d.id === "slope");
  const slopeType = data.find((d) => d.id === "slopeType");
  if (!slope || !slopeType || slope.value === "") return data;
  const chosen = isEdited(slopeType) || (slopeType.source === "manual" && slopeType.value !== "");
  if (chosen) return data;
  const category = slopeTypeFor(slope.value);
  if (category === null) return data;
  const derived: TechnicalDatum = {
    ...slopeType,
    value: category,
    original: category,
    source: "calculated",
    edited: false,
    verified: slopeType.verified && slopeType.value === category,
  };
  return data.map((d) => (d.id === "slopeType" ? derived : d));
}

/** Ids of the data a query fills (not planning) that are still empty, in catalog order. */
export function unfilledAfterQuery(data: TechnicalDatum[]): string[] {
  const byId = new Map(data.map((d) => [d.id, d]));
  return DEFINITIONS.filter((d) => d.source !== "manual" && byId.get(d.id)?.value === "").map((d) => d.id);
}

export function countEdited(data: TechnicalDatum[]): number {
  return data.filter(isEdited).length;
}

export function restoreDatum(d: TechnicalDatum): TechnicalDatum {
  return d.original === null ? d : { ...d, value: d.original };
}

export function markAllVerified(data: TechnicalDatum[]): TechnicalDatum[] {
  return data.map((d) => ({ ...d, verified: true }));
}

export function isValidCadastralReference(ref: string): boolean {
  return validateCadastralReference(ref).valid;
}

const GROUP_BY_ID = new Map(DEFINITIONS.map((d) => [d.id, d.group]));

/** Manual = from the Planning group; an unknown id is considered manual if it has no original. */
function isManual(d: TechnicalDatum): boolean {
  const group = GROUP_BY_ID.get(d.id);
  return group ? group === "planning" : d.original === null;
}

/**
 * New origin data (unverified); the manual ones (planning) of the current state are kept.
 * Plot and conditions data are origin data even if entered by hand after a query failure.
 */
export function requery(current: TechnicalDatum[], incoming: TechnicalDatum[]): TechnicalDatum[] {
  const previousById = new Map(current.map((d) => [d.id, d]));
  return incoming.map((n) => {
    const previous = previousById.get(n.id);
    return previous && isManual(previous) ? { ...previous } : { ...n };
  });
}

// ---- SAMPLE DATA (fictitious; replaceable by the API client) ----

type Values = Readonly<Record<string, string>>;

const RESIDENTIAL: Values = {
  address: "CL EJEMPLO 12", municipality: "VIC (BARCELONA)", propertyClass: "Urbano", use: "Residencial", year: "1958", builtArea: "142", cadastralPlotArea: "96",
  polygonPlotArea: "99,4", coords: "41,93 N · 2,25 E", altitude: "490", slope: "2", slopeType: "Llana (< 3 %)",
  climateZone: "D2", seismicAcceleration: "< 0,04 g", kCoefficient: "1,0", windZone: "C", snowZone: "2", pvProduction: "1390",
};
const INDUSTRIAL: Values = {
  address: "PG EJEMPLO 4", municipality: "SABADELL (BARCELONA)", propertyClass: "Urbano", use: "Industrial", year: "1987", builtArea: "1240", cadastralPlotArea: "3150",
  polygonPlotArea: "3122", coords: "41,55 N · 2,10 E", altitude: "190", slope: "1", slopeType: "Llana (< 3 %)",
  climateZone: "C2", seismicAcceleration: "0,04 g", kCoefficient: "1,0", windZone: "C", snowZone: "2", pvProduction: "1420",
};
const SAMPLE_PLANNING: Values = {
  buildability: "1,5", maxOccupancy: "70", maxHeight: "10,5", floors: "PB+2", streetSetback: "0", boundarySetback: "0", minPlot: "80", calcArea: "Catastral",
};

const RESIDENTIAL_REFERENCE = "1234567DG3413S0001AB";
const QUERY_DATE = "2026-10-18";

function build(origin: Values, manual: Values, verified: boolean): TechnicalDatum[] {
  return DEFINITIONS.map((d) => {
    if (d.group === "planning") {
      return { id: d.id, value: manual[d.id] ?? "", original: null, verified };
    }
    const value = origin[d.id] ?? "";
    return { id: d.id, value, original: value, verified };
  });
}

function copyOf(d: TechnicalData): TechnicalData {
  return { ...d, data: d.data.map((x) => ({ ...x })) };
}

// ---- Public functions (same signatures as the API client) ----

export async function fetchTechnicalData(cadastralReference: string): Promise<TechnicalData> {
  const ref = cadastralReference.trim();
  const origin = ref.toUpperCase() === RESIDENTIAL_REFERENCE ? RESIDENTIAL : INDUSTRIAL;
  return {
    cadastralReference: ref,
    queriedOn: QUERY_DATE,
    data: build(origin, { calcArea: "Catastral" }, false),
  };
}

export async function fetchSavedTechnicalData(code: string): Promise<TechnicalData | null> {
  if (code !== "PRY-EJ-001") return null;
  const data = build(RESIDENTIAL, SAMPLE_PLANNING, true);
  // Two origin data corrected by hand, keeping their original value.
  const edit = (id: string, value: string) => {
    const d = data.find((x) => x.id === id);
    if (d) d.value = value;
  };
  edit("builtArea", "138");
  edit("polygonPlotArea", "98");
  return copyOf({ cadastralReference: RESIDENTIAL_REFERENCE, queriedOn: QUERY_DATE, data });
}
