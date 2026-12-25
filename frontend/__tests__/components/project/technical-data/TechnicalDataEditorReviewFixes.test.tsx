/**
 * E5 · fixes from the 2026-12-03 audit on `<TechnicalDataEditor>` (RGB-26, RGB-28, RGB-32, RGB-51):
 *  - the row shows the datum's real source (a manual datum on a Catastro field says «Manual»);
 *  - an automatic slope says «IGN · estimación» (or «Calculado · estimación» for legacy rows) with the
 *    explanation of its provenance in its description;
 *  - the slope type only says «estimación» while the current slope is also an estimate (RGB-28);
 *  - after editing or restoring the slope, the editor asks for the sheet again and shows the derived
 *    slope type without touching the rest of the data or a draft in another row (RGB-28);
 *  - new prop `sheetReference`: a non-blocking notice when the reference in the field, or the one of the last saved
 *    query, differs from the sheet's (normalized comparison);
 *  - «No se pudieron rellenar» is derived from the loaded data, so it survives a reload (edit mode only);
 *  - empty data are not «sin verificar»: they are counted apart as «N sin dato»;
 *  - the panel description follows the mode (edit, read-only, preview);
 *  - every change the server accepts notifies `TechnicalDataSync` (the brief panel listens).
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TechnicalDataEditor } from "@/components/project/technical-data/TechnicalDataEditor";
import { TechnicalDataSync, useTechnicalDataVersion } from "@/components/project/technical-data/TechnicalDataSync";
import { DEFINITIONS, type TechnicalData, type TechnicalDatum } from "@/lib/technical-data";
import { emptyCatalog, fakeTechnicalDataApi } from "../../../helpers/technical-data-fake-api";

jest.setTimeout(30000);

const REF = "1234567DG3413S0001AB";
const OTHER = "9999999DG3413S0001AB";
const CODE = "PRY-2026-001";

function sheet(overrides: Record<string, Partial<TechnicalDatum>> = {}, extra: Partial<TechnicalData> = {}): TechnicalData {
  const data = emptyCatalog().map((d) => {
    const def = DEFINITIONS.find((x) => x.id === d.id)!;
    return { ...d, original: def.group === "planning" ? null : "", source: def.source, ...overrides[d.id] };
  });
  return { cadastralReference: REF, queriedOn: "2026-10-18", data, ...extra };
}

const FILLED = sheet({
  address: { value: "CL MANUAL 3", original: null, source: "manual" },
  municipality: { value: "MUNI TEST", original: "MUNI TEST" },
  builtArea: { value: "100", original: "100", verified: true },
  slope: { value: "4", original: "4" },
});

const escapeRegex = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const control = (label: string) => screen.getByLabelText(new RegExp(`^${escapeRegex(label)}`));
function rowOf(label: string): HTMLElement {
  let el: HTMLElement | null = control(label).parentElement;
  while (el && el.tagName !== "LI") el = el.parentElement;
  if (!el) throw new Error("row not found");
  return el;
}

function VersionProbe() {
  return <output aria-label="versión">{useTechnicalDataVersion()}</output>;
}

function mount(props: Partial<React.ComponentProps<typeof TechnicalDataEditor>> = {}, initial: TechnicalData = FILLED) {
  const api = fakeTechnicalDataApi({ initial, query: async (reference) => sheet({ address: { value: "CL NUEVA 1", original: "CL NUEVA 1" } }, { cadastralReference: reference }) });
  const user = userEvent.setup();
  const view = render(
    <TechnicalDataSync>
      <TechnicalDataEditor projectCode={CODE} cadastralReference={REF} sheetReference={REF} mode="edit" api={api} {...props} />
      <VersionProbe />
    </TechnicalDataSync>,
  );
  return { user, api, ...view };
}

const loaded = () => screen.findByRole("heading", { name: "Parcela" });

describe("origin of each datum (RGB-28)", () => {
  it("a manual datum on a Catastro field says «Manual»; a queried one keeps «Catastro»", async () => {
    mount();
    await loaded();
    expect(control("Dirección")).toHaveAccessibleDescription(/^Manual/);
    expect(within(rowOf("Dirección")).queryByText("Catastro")).not.toBeInTheDocument();
    expect(control("Municipio")).toHaveAccessibleDescription(/^Catastro/);
  });
});

describe("slope estimate (RGB-26)", () => {
  const IGN_NOTE = "Estimación: pendiente media de la parcela con el modelo del terreno del IGN (5 m).";
  const LEGACY_NOTE =
    "Estimación antigua con una malla de unos 90 m. Vuelve a obtener los datos técnicos para actualizarla.";
  const noteRegex = (text: string) => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));

  it("an automatic slope says it is an estimate and explains the IGN 5 m model", async () => {
    mount();
    await loaded();
    expect(within(rowOf("Pendiente")).getByText("IGN · estimación")).toBeInTheDocument();
    expect(control("Pendiente")).toHaveAccessibleDescription(noteRegex(IGN_NOTE));
  });

  it("a legacy calculated slope keeps its old note and invites to refresh", async () => {
    mount({}, sheet({ slope: { value: "4", original: "4", source: "calculated" } }));
    await loaded();
    expect(within(rowOf("Pendiente")).getByText("Calculado · estimación")).toBeInTheDocument();
    expect(control("Pendiente")).toHaveAccessibleDescription(noteRegex(LEGACY_NOTE));
  });

  it("an edited slope is not an estimate", async () => {
    mount({}, sheet({ slope: { value: "7", original: "4", edited: true } }));
    await loaded();
    expect(within(rowOf("Pendiente")).queryByText("IGN · estimación")).not.toBeInTheDocument();
    expect(within(rowOf("Pendiente")).queryByText("Calculado · estimación")).not.toBeInTheDocument();
    expect(control("Pendiente")).not.toHaveAccessibleDescription(/Estimación/);
  });

  it("the slope type is an estimate while the current slope is too and follows its provenance", async () => {
    mount({}, sheet({ slope: { value: "4", original: "4" }, slopeType: { value: "Suave (3–10 %)", original: "Suave (3–10 %)" } }));
    await loaded();
    expect(within(rowOf("Tipo de pendiente")).getByText("Calculado · estimación")).toBeInTheDocument();
    expect(control("Tipo de pendiente")).toHaveAccessibleDescription(noteRegex(IGN_NOTE));
  });

  it("a slope type next to a legacy slope explains the old grid", async () => {
    mount(
      {},
      sheet({
        slope: { value: "4", original: "4", source: "calculated" },
        slopeType: { value: "Suave (3–10 %)", original: "Suave (3–10 %)" },
      }),
    );
    await loaded();
    expect(control("Tipo de pendiente")).toHaveAccessibleDescription(noteRegex(LEGACY_NOTE));
  });

  it("a slope type next to a slope edited by hand is not an estimate", async () => {
    mount(
      {},
      sheet({
        slope: { value: "15", original: "4", edited: true },
        slopeType: { value: "Moderada (10–20 %)", original: "Moderada (10–20 %)" },
      }),
    );
    await loaded();
    expect(within(rowOf("Tipo de pendiente")).queryByText("Calculado · estimación")).not.toBeInTheDocument();
    expect(control("Tipo de pendiente")).not.toHaveAccessibleDescription(/Estimación/);
  });
});

describe("slope type follows the slope (RGB-28)", () => {
  const SLOPE_SHEET = sheet({
    municipality: { value: "MUNI TEST", original: "MUNI TEST" },
    slope: { value: "2", original: "2" },
    slopeType: { value: "Llana (< 3 %)", original: "Llana (< 3 %)" },
  });
  const EDITED_SLOPE = sheet({
    municipality: { value: "MUNI TEST", original: "MUNI TEST" },
    slope: { value: "15", original: "2", edited: true },
    slopeType: { value: "Moderada (10–20 %)", original: "Moderada (10–20 %)" },
  });

  async function setSlope(user: ReturnType<typeof mount>["user"], value: string) {
    const slope = control("Pendiente");
    await user.clear(slope);
    await user.type(slope, value);
    await user.tab();
  }

  it("after editing the slope it asks for the sheet again and shows the derived type", async () => {
    const { user, api } = mount({}, SLOPE_SHEET);
    await loaded();
    expect(control("Tipo de pendiente")).toHaveValue("Llana (< 3 %)");

    await setSlope(user, "15");

    await waitFor(() => expect(control("Tipo de pendiente")).toHaveValue("Moderada (10–20 %)"));
    expect(api.load).toHaveBeenCalledWith(CODE);
  });

  it("after restoring the slope it shows the type derived from the original value", async () => {
    const { user, api } = mount({}, EDITED_SLOPE);
    await loaded();
    await user.click(within(rowOf("Pendiente")).getByRole("button", { name: /Restaurar/ }));

    await waitFor(() => expect(control("Tipo de pendiente")).toHaveValue("Llana (< 3 %)"));
    expect(api.load).toHaveBeenCalledWith(CODE);
  });

  it("replaces only the slope type with the reloaded sheet", async () => {
    const { user, api } = mount({}, SLOPE_SHEET);
    await loaded();
    const serverSheet: TechnicalData = {
      ...SLOPE_SHEET,
      data: SLOPE_SHEET.data.map((d) => {
        if (d.id === "municipality") return { ...d, value: "MUNI SERVIDOR" };
        if (d.id === "slopeType") return { ...d, value: "Moderada (10–20 %)", original: "Moderada (10–20 %)" };
        return d;
      }),
    };
    api.load.mockResolvedValueOnce(serverSheet);

    await setSlope(user, "15");

    await waitFor(() => expect(control("Tipo de pendiente")).toHaveValue("Moderada (10–20 %)"));
    expect(control("Municipio")).toHaveValue("MUNI TEST");
  });

  it("does not overwrite a draft being typed in another row", async () => {
    const { user } = mount({}, SLOPE_SHEET);
    await loaded();
    const municipality = control("Municipio");
    await user.click(municipality);
    await user.type(municipality, " OTRO");

    // The slope is saved while the other field still has an unsaved draft.
    fireEvent.change(control("Pendiente"), { target: { value: "15" } });
    fireEvent.keyDown(control("Pendiente"), { key: "Enter" });

    await waitFor(() => expect(control("Tipo de pendiente")).toHaveValue("Moderada (10–20 %)"));
    expect(municipality).toHaveValue("MUNI TEST OTRO");
  });
});

describe("reference differs from the sheet's (RGB-51)", () => {
  const MISMATCH = /La referencia consultada no coincide con la de la ficha/;

  it("no notice when the field matches the sheet after normalizing", async () => {
    const { user } = mount({ sheetReference: " 1234567 DG3413S0001AB " });
    await loaded();
    await user.clear(screen.getByLabelText(/Referencia catastral/));
    await user.type(screen.getByLabelText(/Referencia catastral/), "1234567dg3413s0001ab");
    expect(screen.queryByText(MISMATCH)).not.toBeInTheDocument();
  });

  it("no notice while the reference is still being typed (incomplete)", async () => {
    const { user } = mount();
    await loaded();
    await user.clear(screen.getByLabelText(/Referencia catastral/));
    await user.type(screen.getByLabelText(/Referencia catastral/), "9999999");
    expect(screen.queryByText(MISMATCH)).not.toBeInTheDocument();
  });

  it("typing another reference shows a non-blocking notice; the query still runs", async () => {
    const { user, api } = mount();
    await loaded();
    await user.clear(screen.getByLabelText(/Referencia catastral/));
    await user.type(screen.getByLabelText(/Referencia catastral/), OTHER);
    expect(screen.getByText(MISMATCH)).toHaveTextContent(REF);
    await user.click(screen.getByRole("button", { name: "Volver a consultar" }));
    await waitFor(() => expect(api.refresh).toHaveBeenCalledWith(CODE, OTHER));
  });

  it("data queried with another reference than the sheet's are flagged after a reload", async () => {
    mount({}, { ...FILLED, cadastralReference: OTHER });
    await loaded();
    expect(screen.getByText(/Los datos se consultaron con la referencia/)).toHaveTextContent(OTHER);
  });

  it("without a sheet reference there is nothing to compare", async () => {
    mount({ sheetReference: "", cadastralReference: "" }, { ...FILLED, cadastralReference: OTHER });
    await loaded();
    expect(screen.queryByText(MISMATCH)).not.toBeInTheDocument();
    expect(screen.queryByText(/Los datos se consultaron con la referencia/)).not.toBeInTheDocument();
  });
});

describe("unfilled data survive a reload (RGB-51)", () => {
  it("lists the empty automatic data from the loaded sheet", async () => {
    mount();
    await loaded();
    // Design system «Noche» («Lists, not sentences»): the count goes in the title and the data in a list,
    // so the assertions read the list instead of one comma-separated sentence.
    expect(screen.getByText(/^No se pudieron rellenar \d+ datos?\. Introdúcelos a mano\.$/)).toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Datos sin rellenar" });
    expect(list).toHaveTextContent("Clase");
    expect(list).toHaveTextContent("Altitud");
    expect(list).not.toHaveTextContent("Dirección");
    expect(list).not.toHaveTextContent("Edificabilidad");
  });

  it("counts the unfilled data in the title, one list item each", async () => {
    mount();
    await loaded();
    const items = within(screen.getByRole("list", { name: "Datos sin rellenar" })).getAllByRole("listitem");
    expect(screen.getByText(`No se pudieron rellenar ${items.length} datos. Introdúcelos a mano.`)).toBeInTheDocument();
  });

  it("keeps the messages at reading width and the reference field at the width of its content", async () => {
    mount();
    await loaded();
    expect(screen.getByRole("list", { name: "Datos sin rellenar" }).closest("[aria-live]")).toHaveClass("max-w-3xl");
    expect(screen.getByRole("textbox", { name: "Referencia catastral (de la ficha)" })).toHaveClass("w-[26ch]");
  });

  it("no notice without a query or in read-only", async () => {
    mount({}, { ...FILLED, queriedOn: null });
    await loaded();
    expect(screen.queryByText(/^No se pudieron rellenar/)).not.toBeInTheDocument();
  });

  it("read-only does not invite to type them", async () => {
    mount({ mode: "read-only" });
    await loaded();
    expect(screen.queryByText(/^No se pudieron rellenar/)).not.toBeInTheDocument();
  });
});

describe("verification counts (RGB-51)", () => {
  it("empty data are counted apart, not as pending", async () => {
    mount();
    await loaded();
    // Filled: address, municipality, builtArea (verified), slope -> 3 pending; 26 - 4 = 22 empty.
    expect(screen.getByText("3 sin verificar")).toBeInTheDocument();
    expect(screen.getByText("22 sin dato")).toBeInTheDocument();
  });
});

describe("panel description follows the mode (RGB-51)", () => {
  it("edit mode says the data are editable", async () => {
    mount();
    await loaded();
    expect(screen.getByText(/^Todos editables/)).toBeInTheDocument();
  });

  it("read-only says so", async () => {
    mount({ mode: "read-only" });
    await loaded();
    expect(screen.queryByText(/Todos editables/)).not.toBeInTheDocument();
    expect(screen.getByText(/^Solo lectura/)).toBeInTheDocument();
  });

  it("preview says so", async () => {
    mount({ mode: "preview" });
    await loaded();
    expect(screen.queryByText(/Todos editables/)).not.toBeInTheDocument();
    expect(screen.getByText(/^Vista previa/)).toBeInTheDocument();
  });
});

describe("notifies TechnicalDataSync (RGB-32)", () => {
  it("a successful query and a saved datum bump the version; the load does not", async () => {
    const { user } = mount();
    await loaded();
    const version = () => screen.getByRole("status", { name: "versión" });
    expect(version()).toHaveTextContent("0");
    await user.click(screen.getByRole("button", { name: "Volver a consultar" }));
    await waitFor(() => expect(version()).toHaveTextContent("1"));
    await user.click(within(rowOf("Municipio")).getByRole("checkbox"));
    await waitFor(() => expect(version()).toHaveTextContent("2"));
  });
});
