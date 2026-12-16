/**
 * RGB-36 contract of `@/components/deliverables/DeliverablesScreen`:
 *   <DeliverablesScreen code currentPhase deliverables api? />
 *     - The deliverables table of the project: name (button that opens the detail), phase («3 · Anteproyecto»),
 *       documentary state as a chip with text, version and the official folder link (<a target="_blank"
 *       rel="noopener noreferrer">).
 *     - The creation form (name, the project's current phase as server-assigned data, http/https link) validates in the
 *       client and shows the server's field errors next to the field.
 *     - The detail of the clicked deliverable: metadata, and a name/link form only when permissions.can_edit. Issued,
 *       final and archived documents stay locked with the reason visible.
 *     - One button per valid transition of the state; it is enabled only when permissions.actions contains it, and
 *       otherwise disabled with the reason (who can). Emitting asks for confirmation («Una vez emitido no se podrá
 *       modificar»), and after the transition the server's answer replaces the row and the detail.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { DeliverablesScreen } from "@/components/deliverables/DeliverablesScreen";
import { ApiError } from "@/lib/api";
import type { Deliverable, DeliverablesApi } from "@/lib/deliverables";
import {
  API_DELIVERABLE_APPROVED,
  API_DELIVERABLE_DRAFT,
  API_DELIVERABLE_IN_REVIEW,
  API_DELIVERABLE_ISSUED,
  deliverable,
} from "../../helpers/deliverable-fixtures";

const CODE = "PRY-2026-001";
const TABLE = "Entregables del proyecto";
const CREATE_FORM = "Nuevo entregable";
const EDIT_FORM = "Editar entregable";

function fakeApi(overrides: Partial<{ [K in keyof DeliverablesApi]: jest.Mock }> = {}) {
  return {
    list: jest.fn().mockResolvedValue([]),
    create: jest.fn().mockResolvedValue(API_DELIVERABLE_DRAFT),
    edit: jest.fn().mockResolvedValue(API_DELIVERABLE_DRAFT),
    transition: jest.fn().mockResolvedValue(API_DELIVERABLE_ISSUED),
    ...overrides,
  };
}

function setup(docs: Deliverable[], api = fakeApi(), currentPhase = 3) {
  const user = userEvent.setup();
  const view = render(
    <DeliverablesScreen code={CODE} currentPhase={currentPhase} deliverables={docs} api={api as unknown as DeliverablesApi} />,
  );
  return { user, api, ...view };
}

function detail(name: RegExp) {
  const heading = screen.getByRole("heading", { level: 2, name });
  return heading.closest("section") as HTMLElement;
}

describe("deliverables table", () => {
  it("shows name, phase, state in words, version and a folder link that opens in a new tab", () => {
    setup([API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW, API_DELIVERABLE_APPROVED, API_DELIVERABLE_ISSUED]);
    const table = screen.getByRole("table", { name: TABLE });
    expect(within(table).getByText("Memoria descriptiva (ejemplo)")).toBeInTheDocument();
    expect(within(table).getByText("Borrador")).toBeInTheDocument();
    expect(within(table).getByText("En revisión")).toBeInTheDocument();
    expect(within(table).getByText("Aprobado")).toBeInTheDocument();
    expect(within(table).getByText("Emitido")).toBeInTheDocument();
    expect(within(table).getByText("v2")).toBeInTheDocument();
    expect(within(table).getAllByText("3 · Anteproyecto").length).toBe(4);
    const link = within(table).getByRole("link", { name: "Abrir carpeta de Memoria descriptiva (ejemplo)" });
    expect(link).toHaveAttribute("href", "https://ejemplo.example/proyectos/carpeta");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("an empty project says there are no deliverables yet", () => {
    setup([]);
    expect(screen.getByText("Aún no hay entregables. Crea el primero con el formulario de abajo.")).toBeInTheDocument();
  });

  it("clicking the name opens the detail and only the clicked deliverable", async () => {
    const { user } = setup([API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW]);
    await user.click(screen.getByRole("button", { name: "Planos de planta (ejemplo)" }));
    const panel = detail(/Entregable: Planos de planta/);
    expect(within(panel).getByText("v1 · En revisión")).toBeInTheDocument();
    expect(within(panel).getByText("usuario-ejemplo")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: /Entregable: Memoria/ })).not.toBeInTheDocument();
  });
});

describe("transition actions according to the server's permissions", () => {
  it("shows one button per valid transition; the forbidden one is disabled with who can do it", async () => {
    const { user } = setup([API_DELIVERABLE_IN_REVIEW]);
    await user.click(screen.getByRole("button", { name: "Planos de planta (ejemplo)" }));
    const panel = detail(/Entregable: Planos de planta/);
    expect(within(panel).getByRole("button", { name: "Devolver a borrador" })).toBeEnabled();
    expect(within(panel).getByRole("button", { name: "Archivar" })).toBeEnabled();
    expect(within(panel).getByRole("button", { name: "Aprobar" })).toBeDisabled();
    expect(within(panel).getByText("Solo el líder técnico de este proyecto puede aprobar.")).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Emitir" })).not.toBeInTheDocument();
  });

  it("a document in approved state without issuance permission: Emitir is disabled with its reason", async () => {
    const { user } = setup([API_DELIVERABLE_APPROVED]);
    await user.click(screen.getByRole("button", { name: "Estudio geotécnico (ejemplo)" }));
    const panel = detail(/Entregable: Estudio geotécnico/);
    expect(within(panel).getByRole("button", { name: "Emitir" })).toBeDisabled();
    expect(within(panel).getByText("Solo el firmante habilitado de este proyecto puede emitir.")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Archivar" })).toBeEnabled();
  });

  it("emitting asks for confirmation, calls the API and leaves the document issued and locked", async () => {
    const approved = deliverable({
      id: "DLV-EJ-005",
      name: "Proyecto de ejecución (ejemplo)",
      status: "approved",
      version: 2,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      permissions: { can_edit: true, actions: ["issue", "archive"] },
    });
    const issued = deliverable({
      id: "DLV-EJ-005",
      name: "Proyecto de ejecución (ejemplo)",
      status: "issued",
      version: 2,
      reviewer: "lider-ejemplo",
      approver: "lider-ejemplo",
      signatory: "usuario-ejemplo",
      issued_at: "2026-12-16T10:00:00+00:00",
      permissions: { can_edit: false, actions: ["correct", "finalize"] },
    });
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(issued) });
    const { user } = setup([approved], api);
    await user.click(screen.getByRole("button", { name: "Proyecto de ejecución (ejemplo)" }));
    const panel = detail(/Entregable: Proyecto de ejecución/);
    await user.click(within(panel).getByRole("button", { name: "Emitir" }));
    const confirmation = within(panel).getByRole("group", { name: "Confirmar emisión" });
    expect(confirmation).toHaveTextContent("Una vez emitido no se podrá modificar.");
    expect(api.transition).not.toHaveBeenCalled();
    await user.click(within(confirmation).getByRole("button", { name: "Confirmar emisión" }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, "DLV-EJ-005", "issue"));
    expect(await within(panel).findByText("Entregable actualizado")).toBeInTheDocument();
    expect(within(panel).getByText("Emitido")).toBeInTheDocument();
    expect(within(panel).getByText(/no se puede modificar/)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Emitir" })).not.toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Guardar cambios" })).not.toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Subsanar" })).toBeEnabled();
    expect(within(panel).getByRole("button", { name: "Pasar a final" })).toBeEnabled();
  });

  it("cancelling the emission does not call the API", async () => {
    const approved = deliverable({ status: "approved", permissions: { can_edit: true, actions: ["issue", "archive"] } });
    const { user, api } = setup([approved]);
    await user.click(screen.getByRole("button", { name: approved.name }));
    const panel = detail(/Entregable: Memoria/);
    await user.click(within(panel).getByRole("button", { name: "Emitir" }));
    await user.click(within(panel).getByRole("button", { name: "Cancelar" }));
    expect(within(panel).queryByRole("group", { name: "Confirmar emisión" })).not.toBeInTheDocument();
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("a rejected transition shows the server's message as an alert and keeps the document", async () => {
    const message = "No tienes permiso para esta acción sobre el entregable. Pueden hacerlo: Líder técnico.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", message)) });
    const { user } = setup([API_DELIVERABLE_IN_REVIEW], api);
    await user.click(screen.getByRole("button", { name: "Planos de planta (ejemplo)" }));
    const panel = detail(/Entregable: Planos de planta/);
    await user.click(within(panel).getByRole("button", { name: "Devolver a borrador" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent(message);
    expect(within(panel).getByText("v1 · En revisión")).toBeInTheDocument();
  });
});

describe("creation", () => {
  it("validates the name and the link in the client before calling the API", async () => {
    const { user, api } = setup([]);
    const form = screen.getByRole("form", { name: CREATE_FORM });
    expect(within(form).getByText("3 · Anteproyecto")).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Crear entregable" }));
    expect(within(form).getByText("El nombre es obligatorio.")).toBeInTheDocument();
    expect(within(form).getByText("El enlace es obligatorio.")).toBeInTheDocument();
    expect(api.create).not.toHaveBeenCalled();
    await user.type(within(form).getByLabelText("Nombre"), "Memoria (ejemplo)");
    await user.type(within(form).getByLabelText("Enlace a la carpeta oficial"), "no es un enlace");
    await user.click(within(form).getByRole("button", { name: "Crear entregable" }));
    expect(within(form).getByText("El enlace debe empezar por http:// o https:// e incluir el dominio.")).toBeInTheDocument();
    expect(api.create).not.toHaveBeenCalled();
  });

  it("shows the server's field error next to the field", async () => {
    const message = "El campo «Enlace» no es válido: debe empezar por http:// o https:// e incluir el dominio.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(422, "invalid_link", message, "folder_link")) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: CREATE_FORM });
    await user.type(within(form).getByLabelText("Nombre"), "Memoria (ejemplo)");
    await user.type(within(form).getByLabelText("Enlace a la carpeta oficial"), "https://ejemplo.example/carpeta");
    await user.click(within(form).getByRole("button", { name: "Crear entregable" }));
    expect(await within(form).findByText(message)).toBeInTheDocument();
    expect(within(form).getByLabelText("Enlace a la carpeta oficial")).toHaveAttribute("aria-invalid", "true");
  });

  it("creates the deliverable, adds it to the table and opens its detail", async () => {
    const created = deliverable({ id: "DLV-NEW", name: "Nuevo documento (ejemplo)", permissions: { can_edit: true, actions: ["submit", "archive"] } });
    const api = fakeApi({ create: jest.fn().mockResolvedValue(created) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: CREATE_FORM });
    await user.type(within(form).getByLabelText("Nombre"), "  Nuevo documento (ejemplo)  ");
    await user.type(within(form).getByLabelText("Enlace a la carpeta oficial"), "https://ejemplo.example/nuevo");
    await user.click(within(form).getByRole("button", { name: "Crear entregable" }));
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(CODE, {
        name: "Nuevo documento (ejemplo)",
        folder_link: "https://ejemplo.example/nuevo",
      }),
    );
    expect(await within(form).findByText("Entregable creado")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: TABLE })).toHaveTextContent("Nuevo documento (ejemplo)");
    expect(screen.getByRole("heading", { level: 2, name: "Entregable: Nuevo documento (ejemplo)" })).toBeInTheDocument();
  });
});

describe("detail and edition", () => {
  it("edits the name and the link only when the server allows it", async () => {
    const edited = { ...API_DELIVERABLE_DRAFT, name: "Nombre corregido (ejemplo)" };
    const api = fakeApi({ edit: jest.fn().mockResolvedValue(edited) });
    const { user } = setup([API_DELIVERABLE_DRAFT], api);
    await user.click(screen.getByRole("button", { name: "Memoria descriptiva (ejemplo)" }));
    const panel = detail(/Entregable: Memoria descriptiva/);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.clear(within(form).getByLabelText("Nombre"));
    await user.type(within(form).getByLabelText("Nombre"), "Nombre corregido (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(api.edit).toHaveBeenCalledWith(CODE, "DLV-EJ-001", { name: "Nombre corregido (ejemplo)" }));
    expect(await within(panel).findByText("Cambios guardados")).toBeInTheDocument();
    expect(within(panel).getByRole("heading", { level: 2, name: "Entregable: Nombre corregido (ejemplo)" })).toBeInTheDocument();
  });

  it("validates the edited fields before calling the API", async () => {
    const { user, api } = setup([API_DELIVERABLE_DRAFT]);
    await user.click(screen.getByRole("button", { name: "Memoria descriptiva (ejemplo)" }));
    const panel = detail(/Entregable: Memoria descriptiva/);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.clear(within(form).getByLabelText("Nombre"));
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(within(form).getByText("El nombre es obligatorio.")).toBeInTheDocument();
    expect(api.edit).not.toHaveBeenCalled();
  });

  it("without edition permission it is read-only, with the reason visible", async () => {
    const readOnly = deliverable({ permissions: { can_edit: false, actions: [] } });
    const { user } = setup([readOnly]);
    await user.click(screen.getByRole("button", { name: readOnly.name }));
    const panel = detail(/Entregable: Memoria/);
    expect(within(panel).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(panel).getByText("Solo el equipo que edita el proyecto puede modificar este entregable.")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: readOnly.folder_link })).toHaveAttribute("href", readOnly.folder_link);
  });

  it("an issued document is locked with the reason visible and no edit form", async () => {
    const { user } = setup([API_DELIVERABLE_ISSUED]);
    await user.click(screen.getByRole("button", { name: "Memoria de obra (ejemplo)" }));
    const panel = detail(/Entregable: Memoria de obra/);
    expect(within(panel).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(panel).getByText(/El entregable está emitido/)).toBeInTheDocument();
    expect(within(panel).getByText(/no se puede modificar/)).toBeInTheDocument();
    expect(within(panel).getByText("firmante-ejemplo")).toBeInTheDocument();
    expect(within(panel).getByText("02/10/2026")).toBeInTheDocument();
  });
});

describe("accessibility", () => {
  it("no violations with a list, an open detail and a confirmation", async () => {
    const approved = deliverable({
      id: "DLV-EJ-EMIT",
      name: "Documento listo para emitir (ejemplo)",
      status: "approved",
      permissions: { can_edit: true, actions: ["issue", "archive"] },
    });
    const { user, container } = setup([API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW, approved]);
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: approved.name }));
    const panel = detail(/Entregable: Documento listo para emitir/);
    await user.click(within(panel).getByRole("button", { name: "Emitir" }));
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("tester findings (built app)", () => {
  // In the real build a double click on «Confirmar emisión» issued the document and, once the notice pushed the
  // buttons down, its second click landed on «Subsanar»: the document was issued and corrected at once.
  it("the second click of a double click never fires a transition", async () => {
    const issued = deliverable({ ...API_DELIVERABLE_ISSUED, permissions: { can_edit: false, actions: ["correct", "finalize"] } });
    const { user, api } = setup([issued]);
    await user.click(screen.getByRole("button", { name: issued.name }));
    const panel = detail(/Entregable: /);
    fireEvent.click(within(panel).getByRole("button", { name: "Subsanar" }), { detail: 2 });
    fireEvent.click(within(panel).getByRole("button", { name: "Pasar a final" }), { detail: 3 });
    expect(api.transition).not.toHaveBeenCalled();
    fireEvent.click(within(panel).getByRole("button", { name: "Pasar a final" }), { detail: 1 });
    await waitFor(() => expect(api.transition).toHaveBeenCalledTimes(1));
    expect(api.transition).toHaveBeenCalledWith(CODE, issued.id, "finalize");
  });

  it("the second click of a double click on «Confirmar emisión» does not emit again", async () => {
    const approved = deliverable({ status: "approved", permissions: { can_edit: true, actions: ["issue", "archive"] } });
    const { user, api } = setup([approved]);
    await user.click(screen.getByRole("button", { name: approved.name }));
    const panel = detail(/Entregable: Memoria/);
    await user.click(within(panel).getByRole("button", { name: "Emitir" }));
    fireEvent.click(within(panel).getByRole("button", { name: "Confirmar emisión" }), { detail: 2 });
    expect(api.transition).not.toHaveBeenCalled();
  });

  // The detail sits below the creation form: opening a document left the focus (and the view) on the table.
  it("opening a deliverable from the table moves the focus to its detail", async () => {
    const { user } = setup([API_DELIVERABLE_DRAFT, API_DELIVERABLE_IN_REVIEW]);
    await user.click(screen.getByRole("button", { name: "Planos de planta (ejemplo)" }));
    expect(screen.getByRole("region", { name: "Detalle del entregable" })).toHaveFocus();
  });

  // jsdom has no layout, so these pin the classes that keep a long name or a narrow window (320 px) from widening
  // the page: measured in the build, a 300-character name without spaces made the page 3242 px wide.
  it("a long name without spaces wraps inside its cell and the table scrolls within its panel", () => {
    const long = deliverable({ name: "Documento".repeat(33) + "xxx" });
    setup([long]);
    // A minimum width keeps ordinary names whole at 320 px (the table scrolls) instead of splitting every word.
    expect(screen.getByRole("button", { name: long.name })).toHaveClass("wrap-anywhere", "min-w-48");
    expect(screen.getByRole("table", { name: TABLE }).parentElement).toHaveClass("overflow-x-auto");
  });
});
