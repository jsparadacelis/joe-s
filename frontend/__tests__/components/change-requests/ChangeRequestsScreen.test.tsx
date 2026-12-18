/**
 * RGB-38 contract of `@/components/change-requests/ChangeRequestsScreen` (client component):
 *   <ChangeRequestsScreen code changeRequests deliverables api? />
 *     code: string; changeRequests: ChangeRequest[]; deliverables: DeliverableOption[] (the project's deliverables,
 *     to pick affected documents); api: ChangeRequestsApi (from `@/lib/change-requests`; defaults to
 *     changeRequestsApiFor(code)).
 *   Suggested split (the tests only go through the screen): ChangeRequestTable, ChangeRequestForm (one-page form for
 *   creating and editing) and ChangeRequestDetail, all in `frontend/components/change-requests/`.
 *
 *   - Table «Cambios del proyecto»: description (a button that opens the detail; classes `wrap-anywhere min-w-48`),
 *     origin, state as a chip with text, version «vN». The table's parent has `overflow-x-auto`. Empty:
 *     «Aún no hay cambios registrados.»
 *   - «Nuevo cambio» button opens the form «Nuevo cambio» (role form). Fields, by label: Origen, Causa, Descripción,
 *     group «Impacto» with checkboxes Alcance/Diseño/Normativa/Plazo/Documentación (marking one shows the textarea
 *     «Descripción del impacto en el alcance|el diseño|la normativa|el plazo|la documentación»), group «Opciones
 *     estudiadas» («Añadir opción» adds «Opción N», «Quitar opción N» removes it), Recomendación, Decisión, group
 *     «Documentos afectados» (one checkbox per project deliverable, by name, and «Enlaces (uno por línea)»).
 *     Submit «Registrar cambio». Client validation (validateChangeRequestForm) shows the message next to the field
 *     with aria-invalid; texts are trimmed; documents = checked deliverable ids then the non-blank link lines.
 *     A 422 with `field` goes next to that field; 403/404/409 (or 422 without a known field) go in a role="alert".
 *     Success: «Cambio registrado» (role="status"), the row is added and its detail opens.
 *   - Detail: region «Detalle del cambio» (focused when opened from the table), heading h2 «Cambio: <description>»
 *     (class `wrap-anywhere`), «vN · <Estado>», every field read-only, affected documents (deliverables by name, links
 *     as <a target="_blank" rel="noopener noreferrer">), and when decided the date (DD/MM/AAAA), the medium in Spanish
 *     and who recorded it.
 *   - Edit form «Editar cambio» inside the detail only when permissions.can_edit; «Guardar cambios» PATCHes only the
 *     changed fields (the whole impact when an area changes); nothing changed -> «No hay cambios que guardar.» and no
 *     call; success -> «Cambios guardados». Locked states show lockReason(status); without can_edit, EDIT_REASON.
 *   - One button per TRANSITIONS_BY_STATUS[status]; enabled only if in permissions.actions, otherwise disabled with
 *     the reason (ACTION_REASONS) visible and as its accessible description. Analizar/Implantar call
 *     api.transition(code, id, action) right away. Aprobar/Rechazar open the group «Registrar decisión del promotor»
 *     with «Fecha de la decisión» (date input), «Medio de la decisión» (select: Correo, Reunión, Firma, Otro),
 *     «Confirmar aprobación»/«Confirmar rechazo» and «Cancelar»; both fields are required before calling
 *     api.transition(code, id, action, {decision_date, decision_medium}). Success: «Cambio actualizado» and the
 *     server's answer replaces row and detail; failure: the server message in a role="alert".
 *   - A click whose `detail` is above 1 (the second click of a double click) never fires a transition.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { ChangeRequestsScreen } from "@/components/change-requests/ChangeRequestsScreen";
import { ApiError } from "@/lib/api";
import type { ChangeRequest, ChangeRequestsApi, DeliverableOption } from "@/lib/change-requests";
import {
  API_CHANGE_ANALYZED,
  API_CHANGE_APPROVED,
  API_CHANGE_IMPLEMENTED,
  API_CHANGE_PROPOSED,
  API_CHANGE_REJECTED,
  DELIVERABLE_PLANS,
  DELIVERABLES,
  NO_IMPACT,
  changeRequest,
} from "../../helpers/change-request-fixtures";

const CODE = "PRY-2026-001";
const TABLE = "Cambios del proyecto";
const CREATE_FORM = "Nuevo cambio";
const EDIT_FORM = "Editar cambio";
const DECISION_GROUP = "Registrar decisión del promotor";
const DECISION_REASON = "Solo el director de proyecto puede registrar la decisión del promotor.";

function fakeApi(overrides: Partial<{ [K in keyof ChangeRequestsApi]: jest.Mock }> = {}) {
  return {
    list: jest.fn().mockResolvedValue([]),
    create: jest.fn().mockResolvedValue(API_CHANGE_PROPOSED),
    edit: jest.fn().mockResolvedValue(API_CHANGE_PROPOSED),
    transition: jest.fn().mockResolvedValue(API_CHANGE_ANALYZED),
    deliverables: jest.fn().mockResolvedValue(DELIVERABLES),
    ...overrides,
  };
}

function setup(changes: ChangeRequest[], api = fakeApi(), deliverables: DeliverableOption[] = DELIVERABLES) {
  const user = userEvent.setup();
  const view = render(
    <ChangeRequestsScreen
      code={CODE}
      changeRequests={changes}
      deliverables={deliverables}
      api={api as unknown as ChangeRequestsApi}
    />,
  );
  return { user, api, ...view };
}

function panel() {
  return screen.getByRole("region", { name: "Detalle del cambio" });
}

async function open(user: ReturnType<typeof userEvent.setup>, change: ChangeRequest) {
  await user.click(screen.getByRole("button", { name: change.description }));
  return panel();
}

async function openCreateForm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Nuevo cambio" }));
  return screen.getByRole("form", { name: CREATE_FORM });
}

/** The decision group of an analyzed change the project director may decide. */
const DECIDABLE = changeRequest({
  ...API_CHANGE_ANALYZED,
  permissions: { can_edit: true, actions: ["approve", "reject"] },
});

async function openDecision(user: ReturnType<typeof userEvent.setup>, action: "Aprobar" | "Rechazar") {
  const detail = await open(user, DECIDABLE);
  await user.click(within(detail).getByRole("button", { name: action }));
  return { detail, group: within(detail).getByRole("group", { name: DECISION_GROUP }) };
}

async function fillDecision(user: ReturnType<typeof userEvent.setup>, group: HTMLElement, date: string, medium: string) {
  fireEvent.change(within(group).getByLabelText("Fecha de la decisión"), { target: { value: date } });
  await user.selectOptions(within(group).getByLabelText("Medio de la decisión"), medium);
}

describe("change register table", () => {
  it("shows description, origin, state in words and version", () => {
    setup([API_CHANGE_PROPOSED, API_CHANGE_ANALYZED, API_CHANGE_APPROVED, API_CHANGE_REJECTED, API_CHANGE_IMPLEMENTED]);
    const table = screen.getByRole("table", { name: TABLE });
    expect(within(table).getByRole("button", { name: "Ampliar la planta primera (ejemplo)" })).toBeInTheDocument();
    expect(within(table).getByText("Revisión técnica (ejemplo)")).toBeInTheDocument();
    for (const state of ["Propuesto", "Analizado", "Aprobado", "Rechazado", "Implantado"]) {
      expect(within(table).getByText(state)).toBeInTheDocument();
    }
    expect(within(table).getByText("v4")).toBeInTheDocument();
  });

  it("an empty project says there are no changes yet", () => {
    setup([]);
    expect(screen.getByText("Aún no hay cambios registrados.")).toBeInTheDocument();
  });

  it("clicking a description opens only that change and moves the focus to its detail", async () => {
    const { user } = setup([API_CHANGE_PROPOSED, API_CHANGE_ANALYZED]);
    const detail = await open(user, API_CHANGE_ANALYZED);
    expect(detail).toHaveFocus();
    expect(within(detail).getByRole("heading", { level: 2, name: "Cambio: Cambiar la carpintería exterior (ejemplo)" })).toBeInTheDocument();
    expect(within(detail).getByText("v2 · Analizado")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: /Ampliar la planta/ })).not.toBeInTheDocument();
  });
});

describe("creation with the one-page form", () => {
  it("the form is closed until «Nuevo cambio» is pressed", async () => {
    const { user } = setup([]);
    expect(screen.queryByRole("form", { name: CREATE_FORM })).not.toBeInTheDocument();
    const form = await openCreateForm(user);
    for (const label of ["Origen", "Causa", "Descripción", "Recomendación", "Decisión", "Enlaces (uno por línea)"]) {
      expect(within(form).getByLabelText(label)).toBeInTheDocument();
    }
    const impact = within(form).getByRole("group", { name: "Impacto" });
    for (const area of ["Alcance", "Diseño", "Normativa", "Plazo", "Documentación"]) {
      expect(within(impact).getByRole("checkbox", { name: area })).not.toBeChecked();
    }
    const documents = within(form).getByRole("group", { name: "Documentos afectados" });
    expect(within(documents).getByRole("checkbox", { name: DELIVERABLE_PLANS.name })).toBeInTheDocument();
  });

  it("marking an area shows its description field, which is required", async () => {
    const { user, api } = setup([]);
    const form = await openCreateForm(user);
    expect(within(form).queryByLabelText("Descripción del impacto en el alcance")).not.toBeInTheDocument();
    await user.click(within(form).getByRole("checkbox", { name: "Alcance" }));
    const description = within(form).getByLabelText("Descripción del impacto en el alcance");
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(within(form).getByText("Describe el impacto en el alcance.")).toBeInTheDocument();
    expect(description).toHaveAttribute("aria-invalid", "true");
    expect(api.create).not.toHaveBeenCalled();
  });

  it("validates the required texts and the links in the client before calling the API", async () => {
    const { user, api } = setup([]);
    const form = await openCreateForm(user);
    await user.type(within(form).getByLabelText("Enlaces (uno por línea)"), "carpeta compartida");
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(within(form).getByText("El origen es obligatorio.")).toBeInTheDocument();
    expect(within(form).getByText("La causa es obligatoria.")).toBeInTheDocument();
    expect(within(form).getByText("La descripción es obligatoria.")).toBeInTheDocument();
    expect(within(form).getByText("La recomendación es obligatoria.")).toBeInTheDocument();
    expect(
      within(form).getByText("Cada documento debe ser un enlace http:// o https:// o un entregable del proyecto."),
    ).toBeInTheDocument();
    expect(within(form).getByLabelText("Origen")).toHaveAttribute("aria-invalid", "true");
    expect(within(form).getByLabelText("Origen")).toHaveAccessibleDescription("El origen es obligatorio.");
    expect(api.create).not.toHaveBeenCalled();
  });

  it("sends the trimmed form with the marked areas, the options and the affected documents", async () => {
    const created = changeRequest({ id: "c0000000-0000-4000-8000-0000000000aa", description: "Nuevo cambio de prueba (ejemplo)" });
    const api = fakeApi({ create: jest.fn().mockResolvedValue(created) });
    const { user } = setup([], api);
    const form = await openCreateForm(user);
    await user.type(within(form).getByLabelText("Origen"), "  Petición del promotor (ejemplo)  ");
    await user.type(within(form).getByLabelText("Causa"), "Más luz (ejemplo)");
    await user.type(within(form).getByLabelText("Descripción"), "Nuevo cambio de prueba (ejemplo)");
    await user.click(within(form).getByRole("checkbox", { name: "Diseño" }));
    await user.type(within(form).getByLabelText("Descripción del impacto en el diseño"), "Huecos mayores (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Añadir opción" }));
    await user.type(within(form).getByLabelText("Opción 1"), "Ventanas más altas (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Añadir opción" }));
    await user.type(within(form).getByLabelText("Opción 2"), "Lucernario (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Añadir opción" }));
    await user.click(within(form).getByRole("button", { name: "Quitar opción 3" }));
    await user.type(within(form).getByLabelText("Recomendación"), "Ventanas más altas (ejemplo).");
    await user.click(within(form).getByRole("checkbox", { name: DELIVERABLE_PLANS.name }));
    await user.type(
      within(form).getByLabelText("Enlaces (uno por línea)"),
      "https://ejemplo.example/a{Enter}{Enter}  https://ejemplo.example/b  ",
    );
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(CODE, {
        origin: "Petición del promotor (ejemplo)",
        cause: "Más luz (ejemplo)",
        description: "Nuevo cambio de prueba (ejemplo)",
        impact: { ...NO_IMPACT, design: { applies: true, description: "Huecos mayores (ejemplo)" } },
        options: ["Ventanas más altas (ejemplo)", "Lucernario (ejemplo)"],
        recommendation: "Ventanas más altas (ejemplo).",
        decision: "",
        affected_documents: [DELIVERABLE_PLANS.id, "https://ejemplo.example/a", "https://ejemplo.example/b"],
      }),
    );
    expect(await screen.findByText("Cambio registrado")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: TABLE })).toHaveTextContent("Nuevo cambio de prueba (ejemplo)");
    expect(screen.getByRole("heading", { level: 2, name: "Cambio: Nuevo cambio de prueba (ejemplo)" })).toBeInTheDocument();
  });

  async function fillValid(user: ReturnType<typeof userEvent.setup>, form: HTMLElement) {
    await user.type(within(form).getByLabelText("Origen"), "Origen (ejemplo)");
    await user.type(within(form).getByLabelText("Causa"), "Causa (ejemplo)");
    await user.type(within(form).getByLabelText("Descripción"), "Descripción (ejemplo)");
    await user.type(within(form).getByLabelText("Recomendación"), "Recomendación (ejemplo)");
  }

  it("a server 422 on an impact area goes next to that area's description", async () => {
    const message = "El campo «Impacto en el alcance» no es válido: la descripción es obligatoria si el área está marcada.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "impact.scope")) });
    const { user } = setup([], api);
    const form = await openCreateForm(user);
    await fillValid(user, form);
    await user.click(within(form).getByRole("checkbox", { name: "Alcance" }));
    await user.type(within(form).getByLabelText("Descripción del impacto en el alcance"), "Algo (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(await within(form).findByText(message)).toBeInTheDocument();
    expect(within(form).getByLabelText("Descripción del impacto en el alcance")).toHaveAttribute("aria-invalid", "true");
    expect(within(form).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a server 422 on the documents goes next to the links field", async () => {
    const message =
      "El campo «Documentos afectados» no es válido: cada documento debe ser un enlace http:// o https:// o un entregable del proyecto.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "affected_documents")) });
    const { user } = setup([], api);
    const form = await openCreateForm(user);
    await fillValid(user, form);
    await user.click(within(form).getByRole("checkbox", { name: DELIVERABLE_PLANS.name }));
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(await within(form).findByText(message)).toBeInTheDocument();
    expect(within(form).getByLabelText("Enlaces (uno por línea)")).toHaveAttribute("aria-invalid", "true");
  });

  it.each([
    [403, "forbidden", "No tienes permiso para esta acción sobre el cambio. Pueden hacerlo: Director de proyecto."],
    [404, "project_not_found", "No existe el proyecto PRY-2026-001."],
  ])("a server %s goes in an alert, and the form keeps what was typed", async (status, code, message) => {
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(status, code, message)) });
    const { user } = setup([], api);
    const form = await openCreateForm(user);
    await fillValid(user, form);
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
    expect(within(form).getByLabelText("Origen")).toHaveValue("Origen (ejemplo)");
  });
});

describe("detail and edition", () => {
  it("shows every field, the deliverables by name and the links in a new tab", async () => {
    const { user } = setup([API_CHANGE_APPROVED]);
    const detail = await open(user, API_CHANGE_APPROVED);
    expect(within(detail).getByText("v3 · Aprobado")).toBeInTheDocument();
    expect(within(detail).getByText("Petición del promotor (ejemplo)")).toBeInTheDocument();
    expect(within(detail).getByText("El promotor quiere un dormitorio más (ejemplo).")).toBeInTheDocument();
    expect(within(detail).getByText("Un dormitorio más en planta primera (ejemplo).")).toBeInTheDocument();
    expect(within(detail).getByText("Aprovechar el bajo cubierta (ejemplo)")).toBeInTheDocument();
    expect(within(detail).getByText("Se aprueba la cubierta inclinada (ejemplo).")).toBeInTheDocument();
    expect(within(detail).getByText(DELIVERABLE_PLANS.name)).toBeInTheDocument();
    const link = within(detail).getByRole("link", { name: "https://ejemplo.example/carpeta/cambio" });
    expect(link).toHaveAttribute("href", "https://ejemplo.example/carpeta/cambio");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("a decided change shows the date, the medium in Spanish and who recorded it", async () => {
    const { user } = setup([API_CHANGE_APPROVED]);
    const detail = await open(user, API_CHANGE_APPROVED);
    expect(within(detail).getByText("10/12/2026")).toBeInTheDocument();
    expect(within(detail).getByText("Reunión")).toBeInTheDocument();
    expect(within(detail).getByText("director-ejemplo")).toBeInTheDocument();
  });

  it("edits only the changed fields when the server allows it", async () => {
    const edited = { ...API_CHANGE_PROPOSED, origin: "Origen corregido (ejemplo)" };
    const api = fakeApi({ edit: jest.fn().mockResolvedValue(edited) });
    const { user } = setup([API_CHANGE_PROPOSED], api);
    const detail = await open(user, API_CHANGE_PROPOSED);
    const form = within(detail).getByRole("form", { name: EDIT_FORM });
    expect(within(form).getByLabelText("Origen")).toHaveValue(API_CHANGE_PROPOSED.origin);
    expect(within(form).getByRole("checkbox", { name: "Alcance" })).toBeChecked();
    expect(within(form).getByRole("checkbox", { name: DELIVERABLE_PLANS.name })).toBeChecked();
    expect(within(form).getByLabelText("Enlaces (uno por línea)")).toHaveValue("https://ejemplo.example/carpeta/cambio");
    await user.clear(within(form).getByLabelText("Origen"));
    await user.type(within(form).getByLabelText("Origen"), "Origen corregido (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(api.edit).toHaveBeenCalledWith(CODE, API_CHANGE_PROPOSED.id, { origin: "Origen corregido (ejemplo)" }));
    expect(await within(detail).findByText("Cambios guardados")).toBeInTheDocument();
  });

  it("unmarking an area sends the whole impact with that area empty", async () => {
    const { user, api } = setup([API_CHANGE_PROPOSED]);
    const detail = await open(user, API_CHANGE_PROPOSED);
    const form = within(detail).getByRole("form", { name: EDIT_FORM });
    await user.click(within(form).getByRole("checkbox", { name: "Plazo" }));
    expect(within(form).queryByLabelText("Descripción del impacto en el plazo")).not.toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() =>
      expect(api.edit).toHaveBeenCalledWith(CODE, API_CHANGE_PROPOSED.id, {
        impact: { ...API_CHANGE_PROPOSED.impact, schedule: { applies: false, description: "" } },
      }),
    );
  });

  it("saving without changes says so and does not call the API", async () => {
    const { user, api } = setup([API_CHANGE_PROPOSED]);
    const detail = await open(user, API_CHANGE_PROPOSED);
    await user.click(within(detail).getByRole("button", { name: "Guardar cambios" }));
    expect(within(detail).getByText("No hay cambios que guardar.")).toBeInTheDocument();
    expect(api.edit).not.toHaveBeenCalled();
  });

  it("validates the edited fields before calling the API", async () => {
    const { user, api } = setup([API_CHANGE_PROPOSED]);
    const detail = await open(user, API_CHANGE_PROPOSED);
    const form = within(detail).getByRole("form", { name: EDIT_FORM });
    await user.clear(within(form).getByLabelText("Causa"));
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(within(form).getByText("La causa es obligatoria.")).toBeInTheDocument();
    expect(api.edit).not.toHaveBeenCalled();
  });

  it("a 409 when saving (decided meanwhile) goes in an alert", async () => {
    const message = "El cambio está «Aprobado»: ya no se puede modificar.";
    const api = fakeApi({ edit: jest.fn().mockRejectedValue(new ApiError(409, "change_request_locked", message)) });
    const { user } = setup([API_CHANGE_PROPOSED], api);
    const detail = await open(user, API_CHANGE_PROPOSED);
    const form = within(detail).getByRole("form", { name: EDIT_FORM });
    await user.type(within(form).getByLabelText("Decisión"), "Pendiente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(await within(detail).findByRole("alert")).toHaveTextContent(message);
  });
});

describe("read-only changes", () => {
  it.each([
    [API_CHANGE_APPROVED, "El cambio está aprobado: ya no se puede modificar."],
    [API_CHANGE_REJECTED, "El cambio está rechazado: ya no se puede modificar."],
    [API_CHANGE_IMPLEMENTED, "El cambio está implantado: ya no se puede modificar."],
  ])("%#: a decided change has no edit form and shows why", async (change, reason) => {
    const { user } = setup([change]);
    const detail = await open(user, change);
    expect(within(detail).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(detail).queryByRole("button", { name: "Guardar cambios" })).not.toBeInTheDocument();
    expect(within(detail).getByText(reason)).toBeInTheDocument();
  });

  it("without edition permission an open change is read-only with the reason", async () => {
    const readOnly = changeRequest({ permissions: { can_edit: false, actions: [] } });
    const { user } = setup([readOnly]);
    const detail = await open(user, readOnly);
    expect(within(detail).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(detail).getByText("Solo el equipo que edita el proyecto puede modificar este cambio.")).toBeInTheDocument();
    expect(within(detail).getByText(readOnly.origin)).toBeInTheDocument();
  });

  it("a rejected or implemented change offers no transition at all", async () => {
    const { user } = setup([API_CHANGE_REJECTED, API_CHANGE_IMPLEMENTED]);
    for (const change of [API_CHANGE_REJECTED, API_CHANGE_IMPLEMENTED]) {
      const detail = await open(user, change);
      for (const action of ["Analizar", "Aprobar", "Rechazar", "Implantar"]) {
        expect(within(detail).queryByRole("button", { name: action })).not.toBeInTheDocument();
      }
    }
  });
});

describe("transitions according to the server's permissions", () => {
  it("the editing team sees Aprobar and Rechazar disabled, with the reason", async () => {
    const { user } = setup([API_CHANGE_ANALYZED]);
    const detail = await open(user, API_CHANGE_ANALYZED);
    for (const action of ["Aprobar", "Rechazar"]) {
      const button = within(detail).getByRole("button", { name: action });
      expect(button).toBeDisabled();
      expect(button).toHaveAccessibleDescription(DECISION_REASON);
    }
    expect(within(detail).getAllByText(DECISION_REASON).length).toBeGreaterThan(0);
    expect(within(detail).queryByRole("button", { name: "Analizar" })).not.toBeInTheDocument();
    expect(within(detail).queryByRole("button", { name: "Implantar" })).not.toBeInTheDocument();
  });

  it("Analizar is disabled with its reason when the server does not grant it", async () => {
    const proposed = changeRequest({ permissions: { can_edit: false, actions: [] } });
    const { user } = setup([proposed]);
    const detail = await open(user, proposed);
    const button = within(detail).getByRole("button", { name: "Analizar" });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription("Solo el equipo que edita el proyecto puede analizar el cambio.");
  });

  it("Analizar calls the API without a decision and shows the server's answer", async () => {
    const analyzed = changeRequest({ ...API_CHANGE_PROPOSED, status: "analyzed", version: 2, permissions: { can_edit: true, actions: [] } });
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(analyzed) });
    const { user } = setup([API_CHANGE_PROPOSED], api);
    const detail = await open(user, API_CHANGE_PROPOSED);
    await user.click(within(detail).getByRole("button", { name: "Analizar" }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledTimes(1));
    const [code, id, action, decision] = api.transition.mock.calls[0];
    expect([code, id, action]).toEqual([CODE, API_CHANGE_PROPOSED.id, "analyze"]);
    expect(decision).toBeUndefined();
    expect(await within(panel()).findByText("Cambio actualizado")).toBeInTheDocument();
    expect(within(panel()).getByText("v2 · Analizado")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: TABLE })).toHaveTextContent("Analizado");
  });

  it("Implantar on an approved change calls the API and leaves it implemented", async () => {
    const implemented = { ...API_CHANGE_APPROVED, status: "implemented" as const, version: 4, permissions: { can_edit: false, actions: [] } };
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(implemented) });
    const { user } = setup([API_CHANGE_APPROVED], api);
    const detail = await open(user, API_CHANGE_APPROVED);
    await user.click(within(detail).getByRole("button", { name: "Implantar" }));
    await waitFor(() => expect(api.transition.mock.calls[0].slice(0, 3)).toEqual([CODE, API_CHANGE_APPROVED.id, "implement"]));
    expect(await within(panel()).findByText("v4 · Implantado")).toBeInTheDocument();
    expect(within(panel()).getByText("El cambio está implantado: ya no se puede modificar.")).toBeInTheDocument();
  });

  it("a 409 on a transition shows the server's message as an alert and keeps the change", async () => {
    const message = "No se puede analizar un cambio en estado «Analizado»: esa transición no está permitida.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(409, "invalid_transition", message)) });
    const { user } = setup([API_CHANGE_PROPOSED], api);
    const detail = await open(user, API_CHANGE_PROPOSED);
    await user.click(within(detail).getByRole("button", { name: "Analizar" }));
    expect(await within(detail).findByRole("alert")).toHaveTextContent(message);
    expect(within(detail).getByText("v1 · Propuesto")).toBeInTheDocument();
  });
});

describe("the promoter's decision", () => {
  it("Aprobar asks for the date and the medium, both required, before calling the API", async () => {
    const { user, api } = setup([DECIDABLE]);
    const { group } = await openDecision(user, "Aprobar");
    expect(within(group).getByLabelText("Fecha de la decisión")).toHaveAttribute("type", "date");
    const medium = within(group).getByLabelText("Medio de la decisión");
    for (const option of ["Correo", "Reunión", "Firma", "Otro"]) {
      expect(within(medium).getByRole("option", { name: option })).toBeInTheDocument();
    }
    await user.click(within(group).getByRole("button", { name: "Confirmar aprobación" }));
    expect(within(group).getByText("La fecha de la decisión es obligatoria.")).toBeInTheDocument();
    expect(within(group).getByText("El medio de la decisión es obligatorio.")).toBeInTheDocument();
    expect(within(group).getByLabelText("Fecha de la decisión")).toHaveAttribute("aria-invalid", "true");
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("approving sends the date and the medium and leaves the change approved and read-only", async () => {
    const approved = changeRequest({
      ...DECIDABLE,
      status: "approved",
      version: 3,
      decision_date: "2026-12-10",
      decision_medium: "meeting",
      decided_by: "director-ejemplo",
      permissions: { can_edit: false, actions: ["implement"] },
    });
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(approved) });
    const { user } = setup([DECIDABLE], api);
    const { group } = await openDecision(user, "Aprobar");
    await fillDecision(user, group, "2026-12-10", "Reunión");
    await user.click(within(group).getByRole("button", { name: "Confirmar aprobación" }));
    await waitFor(() =>
      expect(api.transition).toHaveBeenCalledWith(CODE, DECIDABLE.id, "approve", {
        decision_date: "2026-12-10",
        decision_medium: "meeting",
      }),
    );
    const detail = panel();
    expect(await within(detail).findByText("Cambio actualizado")).toBeInTheDocument();
    expect(within(detail).getByText("v3 · Aprobado")).toBeInTheDocument();
    expect(within(detail).getByText("El cambio está aprobado: ya no se puede modificar.")).toBeInTheDocument();
    expect(within(detail).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(detail).queryByRole("group", { name: DECISION_GROUP })).not.toBeInTheDocument();
    expect(within(detail).getByText("10/12/2026")).toBeInTheDocument();
    expect(within(detail).getByRole("button", { name: "Implantar" })).toBeEnabled();
  });

  it("rejecting sends the reject action with its date and medium", async () => {
    const rejected = changeRequest({ ...DECIDABLE, status: "rejected", version: 3, permissions: { can_edit: false, actions: [] } });
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(rejected) });
    const { user } = setup([DECIDABLE], api);
    const { group } = await openDecision(user, "Rechazar");
    await fillDecision(user, group, "2026-11-20", "Correo");
    await user.click(within(group).getByRole("button", { name: "Confirmar rechazo" }));
    await waitFor(() =>
      expect(api.transition).toHaveBeenCalledWith(CODE, DECIDABLE.id, "reject", {
        decision_date: "2026-11-20",
        decision_medium: "email",
      }),
    );
    expect(await within(panel()).findByText("v3 · Rechazado")).toBeInTheDocument();
  });

  it("cancelling closes the group without calling the API", async () => {
    const { user, api } = setup([DECIDABLE]);
    const { detail, group } = await openDecision(user, "Aprobar");
    await user.click(within(group).getByRole("button", { name: "Cancelar" }));
    expect(within(detail).queryByRole("group", { name: DECISION_GROUP })).not.toBeInTheDocument();
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("a server 422 on the date goes next to the date field", async () => {
    const message = "El campo «Fecha de la decisión» no es válido: debe estar entre 2000 y 2100.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "decision_date")) });
    const { user } = setup([DECIDABLE], api);
    const { group } = await openDecision(user, "Aprobar");
    await fillDecision(user, group, "2026-12-10", "Firma");
    await user.click(within(group).getByRole("button", { name: "Confirmar aprobación" }));
    expect(await within(group).findByText(message)).toBeInTheDocument();
    expect(within(group).getByLabelText("Fecha de la decisión")).toHaveAttribute("aria-invalid", "true");
  });

  it("a server 403 on the decision goes in an alert", async () => {
    const message = "No tienes permiso para esta acción sobre el cambio. Pueden hacerlo: Director de proyecto.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", message)) });
    const { user } = setup([DECIDABLE], api);
    const { detail, group } = await openDecision(user, "Aprobar");
    await fillDecision(user, group, "2026-12-10", "Otro");
    await user.click(within(group).getByRole("button", { name: "Confirmar aprobación" }));
    expect(await within(detail).findByRole("alert")).toHaveTextContent(message);
    expect(within(detail).getByText("v2 · Analizado")).toBeInTheDocument();
  });
});

describe("tester-style guards (double click, long texts)", () => {
  it("the second click of a double click never fires a transition", async () => {
    const { user, api } = setup([API_CHANGE_PROPOSED]);
    const detail = await open(user, API_CHANGE_PROPOSED);
    fireEvent.click(within(detail).getByRole("button", { name: "Analizar" }), { detail: 2 });
    fireEvent.click(within(detail).getByRole("button", { name: "Analizar" }), { detail: 3 });
    expect(api.transition).not.toHaveBeenCalled();
    fireEvent.click(within(detail).getByRole("button", { name: "Analizar" }), { detail: 1 });
    await waitFor(() => expect(api.transition).toHaveBeenCalledTimes(1));
  });

  it("the second click of a double click on «Confirmar aprobación» does not decide", async () => {
    const { user, api } = setup([DECIDABLE]);
    const { group } = await openDecision(user, "Aprobar");
    await fillDecision(user, group, "2026-12-10", "Reunión");
    fireEvent.click(within(group).getByRole("button", { name: "Confirmar aprobación" }), { detail: 2 });
    expect(api.transition).not.toHaveBeenCalled();
  });

  // jsdom has no layout: these pin the classes that keep a long text or a 320 px window from widening the page.
  it("a long description without spaces wraps in its cell and in the detail heading; the table scrolls in its panel", async () => {
    const long = changeRequest({ description: "Cambio".repeat(60) });
    const { user } = setup([long]);
    const button = screen.getByRole("button", { name: long.description });
    expect(button).toHaveClass("wrap-anywhere", "min-w-48");
    expect(screen.getByRole("table", { name: TABLE }).parentElement).toHaveClass("overflow-x-auto");
    const detail = await open(user, long);
    expect(within(detail).getByRole("heading", { level: 2 })).toHaveClass("wrap-anywhere");
  });

  // Tester (RGB-38 front): at 320 px the origin cell shrank to a few pixels and broke every two letters; it keeps a
  // minimum width so the table scrolls in its panel instead.
  it("the origin keeps a minimum width and still wraps a long text", () => {
    const long = changeRequest({ origin: "Origen".repeat(60) });
    setup([long]);
    expect(screen.getByText(long.origin)).toHaveClass("wrap-anywhere", "min-w-40");
  });
});

describe("accessibility", () => {
  it("no violations with the list, the new form with errors and a detail with the decision group", async () => {
    const { user, container } = setup([API_CHANGE_PROPOSED, DECIDABLE, API_CHANGE_APPROVED]);
    expect(await axe(container)).toHaveNoViolations();
    const form = await openCreateForm(user);
    await user.click(within(form).getByRole("checkbox", { name: "Alcance" }));
    await user.click(within(form).getByRole("button", { name: "Añadir opción" }));
    await user.click(within(form).getByRole("button", { name: "Registrar cambio" }));
    expect(await axe(container)).toHaveNoViolations();
    await openDecision(user, "Aprobar");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("no violations in a read-only detail with disabled actions", async () => {
    const { user, container } = setup([API_CHANGE_ANALYZED, API_CHANGE_REJECTED]);
    await open(user, API_CHANGE_ANALYZED);
    expect(await axe(container)).toHaveNoViolations();
    await open(user, API_CHANGE_REJECTED);
    expect(await axe(container)).toHaveNoViolations();
  });
});

// Tester (RGB-38 front): the focus never falls back to the page body after closing or acting.
describe("focus after closing or acting", () => {
  it("«Cerrar» returns the focus to the row that opened the detail", async () => {
    const { user } = setup([API_CHANGE_PROPOSED, API_CHANGE_APPROVED]);
    const detail = await open(user, API_CHANGE_APPROVED);
    await user.click(within(detail).getByRole("button", { name: "Cerrar" }));
    expect(screen.queryByRole("region", { name: "Detalle del cambio" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: API_CHANGE_APPROVED.description })).toHaveFocus();
  });

  it("«Cancelar» of the new form returns the focus to «Nuevo cambio»", async () => {
    const { user } = setup([API_CHANGE_PROPOSED]);
    const form = await openCreateForm(user);
    await user.click(within(form).getByRole("button", { name: "Cancelar" }));
    expect(screen.getByRole("button", { name: "Nuevo cambio" })).toHaveFocus();
  });

  it("«Cancelar» of the decision group returns the focus to the action that opened it", async () => {
    const { user } = setup([DECIDABLE]);
    const { detail, group } = await openDecision(user, "Rechazar");
    await user.click(within(group).getByRole("button", { name: "Cancelar" }));
    expect(within(detail).getByRole("button", { name: "Rechazar" })).toHaveFocus();
  });

  it("after a transition the focus goes to «Cambio actualizado», not to the page body", async () => {
    const { user } = setup([API_CHANGE_PROPOSED]);
    const detail = await open(user, API_CHANGE_PROPOSED);
    await user.click(within(detail).getByRole("button", { name: "Analizar" }));
    const status = await within(panel()).findByRole("status");
    expect(status).toHaveTextContent("Cambio actualizado");
    await waitFor(() => expect(status).toHaveFocus());
  });
});
