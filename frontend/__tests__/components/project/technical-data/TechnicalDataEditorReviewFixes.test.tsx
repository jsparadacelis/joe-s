/**
 * E5 · fixes from the 2026-12-03 audit on `<TechnicalDataEditor>` (RGB-26, RGB-28, RGB-32, RGB-51):
 *  - the row shows the datum's real source (a manual datum on a Catastro field says «Manual»);
 *  - an automatic slope says «Calculado · estimación» with the grid explanation in its description;
 *  - new prop `sheetReference`: a non-blocking notice when the reference in the field, or the one of the last saved
 *    query, differs from the sheet's (normalized comparison);
 *  - «No se pudieron rellenar» is derived from the loaded data, so it survives a reload (edit mode only);
 *  - empty data are not «sin verificar»: they are counted apart as «N sin dato»;
 *  - the panel description follows the mode (edit, read-only, preview);
 *  - every change the server accepts notifies `TechnicalDataSync` (the brief panel listens).
 */
import { render, screen, waitFor, within } from "@testing-library/react";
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
  it("an automatic slope says it is an estimate and explains the grid", async () => {
    mount();
    await loaded();
    expect(within(rowOf("Pendiente")).getByText("Calculado · estimación")).toBeInTheDocument();
    expect(control("Pendiente")).toHaveAccessibleDescription(/Estimación con una malla de unos 90 m; puede no reflejar parcelas pequeñas/);
  });

  it("an edited slope is not an estimate", async () => {
    mount({}, sheet({ slope: { value: "7", original: "4", edited: true } }));
    await loaded();
    expect(within(rowOf("Pendiente")).queryByText("Calculado · estimación")).not.toBeInTheDocument();
    expect(control("Pendiente")).not.toHaveAccessibleDescription(/malla/);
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
    const notice = screen.getByText(/^No se pudieron rellenar:/);
    expect(notice).toHaveTextContent("Clase");
    expect(notice).toHaveTextContent("Altitud");
    expect(notice).not.toHaveTextContent("Dirección");
    expect(notice).not.toHaveTextContent("Edificabilidad");
    expect(notice).toHaveTextContent("Introdúcelos a mano.");
  });

  it("no notice without a query or in read-only", async () => {
    mount({}, { ...FILLED, queriedOn: null });
    await loaded();
    expect(screen.queryByText(/^No se pudieron rellenar:/)).not.toBeInTheDocument();
  });

  it("read-only does not invite to type them", async () => {
    mount({ mode: "read-only" });
    await loaded();
    expect(screen.queryByText(/^No se pudieron rellenar:/)).not.toBeInTheDocument();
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
