/**
 * RGB-35 contract of `@/components/project/preliminary/PreliminaryForm` (to be created):
 *   <PreliminaryForm preliminaryPackage save? onSaved? />
 *     preliminaryPackage: PreliminaryPackage; save?: (update: PreliminaryUpdate) => Promise<PreliminaryPackage>
 *       default: savePreliminaryPackage(preliminaryPackage.code, update)
 *     onSaved?: (pkg: PreliminaryPackage) => void   called once per successful save with what the API returned
 *   Editable only with permissions.can_edit. Then <form aria-label="Paquete de anteproyecto"> with one control per point,
 *   labelled with its exact Spanish label:
 *     «Alternativas estudiadas» textarea, one per line; «Coste objetivo» text input (inputMode decimal), the plain number;
 *     «Materialidad e imágenes» textarea, one URL per line; «Aprobación del cliente» input type=date (the approval date).
 *   All four are required to promote: aria-required="true" and an aria-describedby hint containing «Obligatorio».
 *   The hint of the lists says how to fill them (/una por línea/i); the approval hint names who registered it when there
 *   is one (/demo-user/).
 *   Button «Guardar paquete». Sends ONLY the changed points in one request {fields}: lists as arrays (trimmed, blank
 *   lines dropped; an emptied list is []), cost as a number (blank -> null), approval as {date} (blank -> null). Never
 *   sends registered_by. Nothing changed -> no request and role="status" «No hay cambios que guardar».
 *   Client validation (validatePreliminaryField): the first invalid control gets aria-invalid="true", the message in an
 *   element referenced by its aria-describedby, focus on it, and NO request.
 *   While saving «Guardando…», controls disabled, a double submit sends once.
 *   Success: role="status" «Paquete guardado» focused; onSaved(result); controls re-synced to the returned package.
 *   Errors: 422 invalid_field with `field` -> message next to that control (aria-invalid), focus on it. Other errors ->
 *   role="alert" focused with the server message, drafts kept. 403 -> alert and read-only. 409 package_not_editable ->
 *   alert, read-only and «Recargar» (router.refresh()).
 *   Without can_edit: no form, no «Guardar paquete», no textbox; a read-only <dl> under the four labels: alternatives as a
 *   list, the cost formatted in euros (/250\.000/ and /€/), the links as links, the approval date; empty -> «Sin rellenar».
 */
const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { PreliminaryForm } from "@/components/project/preliminary/PreliminaryForm";
import { ApiError } from "@/lib/api";
import { validatePreliminaryField, type PreliminaryPackage } from "@/lib/preliminary";
import {
  API_PACKAGE_COMPLETE,
  API_PACKAGE_EMPTY,
  API_PACKAGE_READ_ONLY,
  preliminary,
} from "../../../helpers/preliminary-fixtures";

beforeEach(() => mockRefresh.mockClear());

const asPackage = (p: unknown) => p as PreliminaryPackage;
const COMPLETE = asPackage(API_PACKAGE_COMPLETE);
const EMPTY = asPackage(API_PACKAGE_EMPTY);
const SAVE = "Guardar paquete";
const FORM = "Paquete de anteproyecto";

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => ((resolve = res), (reject = rej)));
  return { promise, resolve, reject };
}

function setup(source: PreliminaryPackage = COMPLETE, save: jest.Mock = jest.fn().mockResolvedValue(source), onSaved = jest.fn()) {
  const user = userEvent.setup();
  const view = render(<PreliminaryForm preliminaryPackage={source} save={save} onSaved={onSaved} />);
  return { user, save, onSaved, ...view };
}
const control = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
const saveButton = () => screen.getByRole("button", { name: SAVE });
const failing = (status: number, code: string, message: string, field?: string) =>
  jest.fn().mockRejectedValue(new ApiError(status, code, message, field));

describe("<PreliminaryForm> editable", () => {
  it("renders the four labelled controls, prefilled", () => {
    setup();
    expect(screen.getByRole("form", { name: FORM })).toBeInTheDocument();
    expect(control("Alternativas estudiadas").tagName).toBe("TEXTAREA");
    expect(control("Alternativas estudiadas")).toHaveValue("Rehabilitación integral\nAmpliación en dos plantas");
    expect(control("Coste objetivo").tagName).toBe("INPUT");
    expect(control("Coste objetivo")).toHaveAttribute("inputmode", "decimal");
    expect(control("Coste objetivo")).toHaveValue("250000");
    expect(control("Materialidad e imágenes").tagName).toBe("TEXTAREA");
    expect(control("Materialidad e imágenes")).toHaveValue("https://ejemplo.example/carpeta-anteproyecto");
    expect(control("Aprobación del cliente")).toHaveAttribute("type", "date");
    expect(control("Aprobación del cliente")).toHaveValue("2026-12-01");
  });

  it("an empty package comes as empty controls", () => {
    setup(EMPTY);
    for (const label of ["Alternativas estudiadas", "Coste objetivo", "Materialidad e imágenes", "Aprobación del cliente"]) {
      expect(control(label)).toHaveValue("");
    }
  });

  it("marks the four points as required, with hints", () => {
    setup();
    for (const label of ["Alternativas estudiadas", "Coste objetivo", "Materialidad e imágenes", "Aprobación del cliente"]) {
      expect(control(label)).toHaveAttribute("aria-required", "true");
      expect(control(label)).toHaveAccessibleDescription(/Obligatorio/);
    }
    expect(control("Alternativas estudiadas")).toHaveAccessibleDescription(/una por línea/i);
    expect(control("Materialidad e imágenes")).toHaveAccessibleDescription(/una por línea/i);
  });

  it("the approval hint says who registered it", () => {
    setup();
    expect(control("Aprobación del cliente")).toHaveAccessibleDescription(/demo-user/);
  });

  it("has a «Guardar paquete» button", () => {
    setup();
    expect(saveButton()).toBeEnabled();
  });
});

describe("<PreliminaryForm> saving", () => {
  it("sends only the changed point and shows «Paquete guardado» focused", async () => {
    const saved = preliminary({ fields: { target_cost: 300000 } });
    const { user, save, onSaved } = setup(COMPLETE, jest.fn().mockResolvedValue(saved));
    await user.clear(control("Coste objetivo"));
    await user.type(control("Coste objetivo"), " 300000 ");
    await user.click(saveButton());
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith({ fields: { target_cost: 300000 } });
    expect(onSaved).toHaveBeenCalledWith(saved);
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("Paquete guardado");
    await waitFor(() => expect(status).toHaveFocus());
  });

  it("sends the lists as arrays of trimmed lines without blanks, and the approval as {date}", async () => {
    const { user, save } = setup(EMPTY, jest.fn().mockResolvedValue(COMPLETE));
    await user.type(control("Alternativas estudiadas"), "  Opción A {enter}{enter}Opción B");
    await user.type(control("Materialidad e imágenes"), "https://ejemplo.example/a{enter}  {enter}https://ejemplo.example/b ");
    await user.type(control("Coste objetivo"), "1200.50");
    await user.type(control("Aprobación del cliente"), "2026-12-05");
    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith({
      fields: {
        alternatives: ["Opción A", "Opción B"],
        target_cost: 1200.5,
        materiality_links: ["https://ejemplo.example/a", "https://ejemplo.example/b"],
        client_approval: { date: "2026-12-05" },
      },
    });
  });

  it("emptying the points clears them: [] for the lists, null for the cost and the approval", async () => {
    const { user, save } = setup(COMPLETE, jest.fn().mockResolvedValue(EMPTY));
    await user.clear(control("Alternativas estudiadas"));
    await user.clear(control("Coste objetivo"));
    await user.clear(control("Materialidad e imágenes"));
    await user.clear(control("Aprobación del cliente"));
    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith({
      fields: { alternatives: [], target_cost: null, materiality_links: [], client_approval: null },
    });
  });

  it("adding only blank lines is not a change", async () => {
    const { user, save } = setup();
    await user.type(control("Alternativas estudiadas"), "{enter}{enter}");
    await user.click(saveButton());
    expect(save).not.toHaveBeenCalled();
    expect(await screen.findByRole("status")).toHaveTextContent("No hay cambios que guardar");
  });

  it("never sends who registered the approval", async () => {
    const { user, save } = setup();
    await user.clear(control("Aprobación del cliente"));
    await user.type(control("Aprobación del cliente"), "2026-12-10");
    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith({ fields: { client_approval: { date: "2026-12-10" } } });
  });

  it("re-syncs the controls to the package the API returned", async () => {
    const saved = preliminary({ fields: { alternatives: ["Devuelta por el servidor"] } });
    const { user } = setup(COMPLETE, jest.fn().mockResolvedValue(saved));
    await user.clear(control("Alternativas estudiadas"));
    await user.type(control("Alternativas estudiadas"), "Escrita");
    await user.click(saveButton());
    await screen.findByText("Paquete guardado");
    expect(control("Alternativas estudiadas")).toHaveValue("Devuelta por el servidor");
  });

  it("while saving: «Guardando…», disabled controls and a double submit sends once", async () => {
    const pending = deferred<PreliminaryPackage>();
    const { user, save } = setup(COMPLETE, jest.fn().mockReturnValue(pending.promise));
    await user.clear(control("Coste objetivo"));
    await user.type(control("Coste objetivo"), "1");
    await user.dblClick(saveButton());
    expect(save).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Guardando…" })).toBeDisabled();
    expect(control("Coste objetivo")).toBeDisabled();
    pending.resolve(COMPLETE);
    expect(await screen.findByRole("status")).toHaveTextContent("Paquete guardado");
  });
});

describe("<PreliminaryForm> client validation", () => {
  it.each([
    ["Coste objetivo", "target_cost", "0"],
    ["Materialidad e imágenes", "materiality_links", "carpeta en el servidor"],
    ["Alternativas estudiadas", "alternatives", "x".repeat(501)],
  ] as const)("an invalid «%s» is marked next to the control, focused, and nothing is sent", async (label, id, draft) => {
    const { user, save } = setup();
    await user.clear(control(label));
    await user.click(control(label));
    await user.paste(draft);
    await user.click(saveButton());
    expect(save).not.toHaveBeenCalled();
    const field = control(label);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(expect.stringContaining(validatePreliminaryField(id, draft) as string));
    await waitFor(() => expect(field).toHaveFocus());
  });

  it("fixing the value clears the error on the next save", async () => {
    const { user, save } = setup();
    await user.clear(control("Coste objetivo"));
    await user.type(control("Coste objetivo"), "0");
    await user.click(saveButton());
    await user.clear(control("Coste objetivo"));
    await user.type(control("Coste objetivo"), "10");
    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith({ fields: { target_cost: 10 } });
    expect(control("Coste objetivo")).not.toHaveAttribute("aria-invalid", "true");
  });
});

describe("<PreliminaryForm> server errors", () => {
  async function saveWith(save: jest.Mock) {
    const view = setup(COMPLETE, save);
    await view.user.clear(control("Coste objetivo"));
    await view.user.type(control("Coste objetivo"), "300000");
    await view.user.click(saveButton());
    return view;
  }

  it("422 invalid_field with a field: the message next to that control, focused", async () => {
    const message = "El campo «Materialidad e imágenes» no es válido: debe ser una URL http o https.";
    await saveWith(failing(422, "invalid_field", message, "materiality_links"));
    const field = control("Materialidad e imágenes");
    await waitFor(() => expect(field).toHaveAttribute("aria-invalid", "true"));
    expect(field).toHaveAccessibleDescription(expect.stringContaining(message));
    await waitFor(() => expect(field).toHaveFocus());
    expect(saveButton()).toBeEnabled();
  });

  it.each([
    [422, "invalid_request", "La petición no es válida."],
    [404, "project_not_found", "No existe el proyecto PRY-2026-001."],
  ])("%s %s: a focused alert with the message, drafts kept", async (status, code, message) => {
    await saveWith(failing(status, code, message));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    await waitFor(() => expect(alert).toHaveFocus());
    expect(control("Coste objetivo")).toHaveValue("300000");
  });

  it("403: the alert and the form becomes read-only", async () => {
    const message = "No tienes autoridad para esta acción en la fase 3.";
    await saveWith(failing(403, "no_authority", message));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("form", { name: FORM })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: SAVE })).not.toBeInTheDocument();
  });

  it("409 package_not_editable: alert, read-only and «Recargar»", async () => {
    const message = "El paquete de anteproyecto solo se puede editar o promover en la fase 3.";
    const { user } = await saveWith(failing(409, "package_not_editable", message));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByRole("button", { name: SAVE })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recargar" }));
    expect(mockRefresh).toHaveBeenCalledTimes(1);
  });

  it("a non-ApiError failure shows the generic Spanish message", async () => {
    await saveWith(jest.fn().mockRejectedValue(new Error("boom")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ocurrió un error inesperado. Inténtalo de nuevo.");
  });
});

describe("<PreliminaryForm> read-only", () => {
  it("no form, no save button and no textbox; the values under their labels", () => {
    setup(asPackage(API_PACKAGE_READ_ONLY));
    expect(screen.queryByRole("form", { name: FORM })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: SAVE })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.getByText("Rehabilitación integral")).toBeInTheDocument();
    expect(screen.getByText("Ampliación en dos plantas")).toBeInTheDocument();
    expect(screen.getByText(/250\.000/)).toHaveTextContent(/€/);
    expect(screen.getByRole("link", { name: /ejemplo\.example\/carpeta-anteproyecto/ })).toHaveAttribute(
      "href",
      "https://ejemplo.example/carpeta-anteproyecto",
    );
    for (const label of ["Alternativas estudiadas", "Coste objetivo", "Materialidad e imágenes", "Aprobación del cliente"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it("empty points read «Sin rellenar»", () => {
    setup(asPackage(preliminary({ ...API_PACKAGE_EMPTY, permissions: { can_edit: false, can_promote: false } })));
    expect(screen.getAllByText("Sin rellenar")).toHaveLength(4);
  });

  it("the alternatives are a list", () => {
    setup(asPackage(API_PACKAGE_READ_ONLY));
    const item = screen.getByText("Rehabilitación integral").closest("li");
    expect(item).not.toBeNull();
    expect(within(item!.parentElement as HTMLElement).getAllByRole("listitem")).toHaveLength(2);
  });
});

describe("<PreliminaryForm> accessibility", () => {
  it("no violations editable, with a validation error, after saving and read-only", async () => {
    const editable = setup();
    expect(await axe(editable.container)).toHaveNoViolations();
    await editable.user.clear(control("Coste objetivo"));
    await editable.user.type(control("Coste objetivo"), "0");
    await editable.user.click(saveButton());
    expect(await axe(editable.container)).toHaveNoViolations();
    await editable.user.clear(control("Coste objetivo"));
    await editable.user.type(control("Coste objetivo"), "5");
    await editable.user.click(saveButton());
    await screen.findByText("Paquete guardado");
    expect(await axe(editable.container)).toHaveNoViolations();
    editable.unmount();
    const readOnly = setup(asPackage(API_PACKAGE_READ_ONLY));
    expect(await axe(readOnly.container)).toHaveNoViolations();
  });
});
