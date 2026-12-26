/**
 * E5 · fixes from the 2026-12-03 audit (RGB-26, RGB-28, RGB-51), pure functions of `@/lib/technical-data`:
 *   originLabel(definition, datum): the datum's real source when it differs from the catalog's; the catalog origin
 *     when it matches or when the datum has no source (the fictitious PRY-EJ data).
 *   isEstimate(definition, datum, slope): slope and slope type taken as they came from the automatic source
 *     (IGN relief or legacy calculated grid); the type is only an estimate while the current slope is too (RGB-28).
 *   estimateNote(definition, datum, slope): the explanation of the estimate, by slope provenance (RGB-26).
 *   slopeTypeFor(value): the catalog category of a slope, with the same cuts as the server (RGB-28).
 *   countPending ignores empty data; countEmpty counts them.
 *   unfilledAfterQuery(data): automatic (non-planning) data that are still empty, in catalog order.
 */
import {
  DEFINITIONS,
  countEmpty,
  countPending,
  estimateNote,
  isEstimate,
  originLabel,
  slopeTypeFor,
  unfilledAfterQuery,
  type TechnicalDatum,
} from "@/lib/technical-data";
import { sameCadastralReference } from "@/lib/cadastral-reference";

const def = (id: string) => DEFINITIONS.find((d) => d.id === id)!;
const datum = (over: Partial<TechnicalDatum> = {}): TechnicalDatum => ({
  id: "address",
  value: "CL TEST 1",
  original: "CL TEST 1",
  verified: false,
  ...over,
});

describe("catalog sources", () => {
  it("every definition carries the server's source id", () => {
    expect(def("address").source).toBe("catastro");
    expect(def("polygonPlotArea").source).toBe("inspire");
    expect(def("altitude").source).toBe("open_meteo");
    expect(def("slope").source).toBe("ign");
    expect(def("slopeType").source).toBe("calculated");
    expect(def("climateZone").source).toBe("cte");
    expect(def("seismicAcceleration").source).toBe("ncse");
    expect(def("pvProduction").source).toBe("pvgis");
    expect(def("buildability").source).toBe("manual");
  });
});

describe("originLabel", () => {
  it("a datum typed in by hand on a Catastro field says «Manual», not «Catastro»", () => {
    expect(originLabel(def("address"), datum({ source: "manual", original: null, value: "CL MANUAL 3" }))).toBe("Manual");
  });
  it("a datum from its catalog source keeps the detailed catalog origin", () => {
    expect(originLabel(def("coords"), datum({ id: "coords", source: "catastro" }))).toBe("Catastro (CPMRC)");
    expect(originLabel(def("climateZone"), datum({ id: "climateZone", source: "cte" }))).toBe("CTE DB-HE · Anejo B");
  });
  it("an edited datum keeps the catalog origin (the «Editado» chip tells the change)", () => {
    expect(originLabel(def("builtArea"), datum({ id: "builtArea", source: "catastro", value: "90", original: "100", edited: true }))).toBe(
      "Catastro",
    );
  });
  it("without a source (sample data) the catalog origin is used", () => {
    expect(originLabel(def("slope"), datum({ id: "slope" }))).toBe("IGN");
  });
  it("a legacy calculated slope is named «Calculado»", () => {
    expect(originLabel(def("slope"), datum({ id: "slope", source: "calculated" }))).toBe("Calculado");
  });
  it("another known source is named in Spanish; an unknown one comes back as given", () => {
    expect(originLabel(def("address"), datum({ source: "open_meteo" }))).toBe("Open-Meteo");
    expect(originLabel(def("address"), datum({ source: "mystery" }))).toBe("mystery");
  });
});

describe("isEstimate", () => {
  const slope = (over: Partial<TechnicalDatum> = {}) => datum({ id: "slope", value: "4", original: "4", source: "ign", ...over });
  const slopeType = (over: Partial<TechnicalDatum> = {}) =>
    datum({ id: "slopeType", value: "Suave (3–10 %)", original: "Suave (3–10 %)", source: "calculated", ...over });
  it("an automatic slope with a value is an estimate", () => {
    expect(isEstimate(def("slope"), slope())).toBe(true);
    expect(isEstimate(def("slopeType"), slopeType(), slope())).toBe(true);
  });
  it("a legacy calculated slope is still an estimate", () => {
    expect(isEstimate(def("slope"), slope({ source: "calculated" }))).toBe(true);
    expect(isEstimate(def("slopeType"), slopeType(), slope({ source: "calculated" }))).toBe(true);
  });
  it("sample data without a source count as automatic", () => {
    expect(isEstimate(def("slope"), slope({ source: undefined }))).toBe(true);
  });
  it("an edited, manual or empty slope is not an estimate", () => {
    expect(isEstimate(def("slope"), slope({ value: "7", edited: true }))).toBe(false);
    expect(isEstimate(def("slope"), slope({ value: "7", original: null, source: "manual" }))).toBe(false);
    expect(isEstimate(def("slope"), slope({ value: "", original: "" }))).toBe(false);
  });
  it("a slope type is only an estimate while the current slope is too", () => {
    expect(isEstimate(def("slopeType"), slopeType(), slope())).toBe(true);
    expect(isEstimate(def("slopeType"), slopeType(), slope({ value: "7", edited: true }))).toBe(false);
    expect(isEstimate(def("slopeType"), slopeType(), slope({ value: "7", original: null, source: "manual" }))).toBe(false);
    expect(isEstimate(def("slopeType"), slopeType(), slope({ value: "", original: "" }))).toBe(false);
    expect(isEstimate(def("slopeType"), slopeType())).toBe(false);
  });
  it("other data are never estimates", () => {
    expect(isEstimate(def("altitude"), datum({ id: "altitude", value: "490", original: "490", source: "open_meteo" }))).toBe(false);
  });
});

describe("estimateNote", () => {
  const slope = (over: Partial<TechnicalDatum> = {}) => datum({ id: "slope", value: "4", original: "4", source: "ign", ...over });
  const slopeType = (over: Partial<TechnicalDatum> = {}) =>
    datum({ id: "slopeType", value: "Suave (3–10 %)", original: "Suave (3–10 %)", source: "calculated", ...over });
  const IGN_NOTE = "Estimación: pendiente media de la parcela con el modelo del terreno del IGN (5 m).";
  const LEGACY_NOTE =
    "Estimación antigua con una malla de unos 90 m. Vuelve a obtener los datos técnicos para actualizarla.";

  it("a new IGN slope or a sample without source explains the 5 m model", () => {
    expect(estimateNote(def("slope"), slope())).toBe(IGN_NOTE);
    expect(estimateNote(def("slope"), slope({ source: undefined }))).toBe(IGN_NOTE);
  });

  it("a legacy calculated slope explains the old ~90 m grid", () => {
    expect(estimateNote(def("slope"), slope({ source: "calculated" }))).toBe(LEGACY_NOTE);
  });

  it("the slope type note follows the slope provenance", () => {
    expect(estimateNote(def("slopeType"), slopeType(), slope())).toBe(IGN_NOTE);
    expect(estimateNote(def("slopeType"), slopeType(), slope({ source: "calculated" }))).toBe(LEGACY_NOTE);
  });

  it("an edited, manual or empty slope has no note", () => {
    expect(estimateNote(def("slope"), slope({ value: "7", edited: true }))).toBeNull();
    expect(estimateNote(def("slope"), slope({ value: "7", original: null, source: "manual" }))).toBeNull();
    expect(estimateNote(def("slope"), slope({ value: "", original: "" }))).toBeNull();
    expect(estimateNote(def("slopeType"), slopeType(), slope({ value: "7", edited: true }))).toBeNull();
  });
});

describe("slopeTypeFor", () => {
  it.each([
    ["0", "Llana (< 3 %)"],
    ["2,9", "Llana (< 3 %)"],
    ["3", "Suave (3–10 %)"],
    ["9.99", "Suave (3–10 %)"],
    ["10", "Moderada (10–20 %)"],
    ["20", "Pronunciada (20–35 %)"],
    ["35", "Pronunciada (20–35 %)"],
    ["35,1", "Muy pronunciada (> 35 %)"],
  ])("%s %% -> %s (server cuts)", (value, category) => {
    expect(slopeTypeFor(value)).toBe(category);
  });
  it("no category for a blank, negative or non-numeric slope", () => {
    expect(slopeTypeFor("")).toBeNull();
    expect(slopeTypeFor("-1")).toBeNull();
    expect(slopeTypeFor("abc")).toBeNull();
  });
});

describe("pending and empty counts", () => {
  const list = [
    datum({ id: "a", value: "x", verified: true }),
    datum({ id: "b", value: "y" }),
    datum({ id: "c", value: "", original: "" }),
    datum({ id: "d", value: "", original: null }),
  ];
  it("empty data are not pending verification", () => {
    expect(countPending(list)).toBe(1);
  });
  it("countEmpty counts the data without a value", () => {
    expect(countEmpty(list)).toBe(2);
    expect(countEmpty([])).toBe(0);
  });
});

describe("unfilledAfterQuery", () => {
  it("lists the automatic data still empty, in catalog order, and skips planning", () => {
    const data = DEFINITIONS.map((d) => ({
      id: d.id,
      value: ["altitude", "address", "buildability", "pvProduction"].includes(d.id) ? "" : "1",
      original: null,
      verified: false,
    }));
    expect(unfilledAfterQuery(data)).toEqual(["address", "altitude", "pvProduction"]);
  });
});

describe("sameCadastralReference", () => {
  it("compares after trimming, upper casing and removing spaces", () => {
    expect(sameCadastralReference(" 1234567dg3413s0001ab ", "1234567DG3413S0001AB")).toBe(true);
    expect(sameCadastralReference("1234567 DG3413S 0001AB", "1234567DG3413S0001AB")).toBe(true);
    expect(sameCadastralReference("1234567DG3413S0001AB", "9999999DG3413S0001AB")).toBe(false);
  });
});
