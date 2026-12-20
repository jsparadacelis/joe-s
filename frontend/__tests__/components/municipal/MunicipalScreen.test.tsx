/**
 * RGB-37 contract of `@/components/municipal/MunicipalScreen` (the «Trámite municipal» tab):
 *   <MunicipalScreen code reading deliverables today? api? />
 *     reading: MunicipalReading, deliverables: Deliverable[] (names and issued ones; may be empty), today: ISO date,
 *     api: MunicipalApi (defaults to municipalApiFor(code)).
 *
 *   - Without procedure: explanation and, if `can_present`, form «Presentar trámite» with the date «Fecha prevista de
 *     respuesta» (prefilled with today + 30 days) and submit «Presentar»; otherwise PRESENT_UNAVAILABLE.
 *   - Panel «Estado del trámite»: the status label, «Presentado el dd/mm/aaaa», the version and, while the
 *     authority must answer (presented / corrected), the authority wait pause; granted: «Concedida el dd/mm/aaaa».
 *   - Open requirement (region «Requerimiento abierto»): description, received and due dates (dd/mm/aaaa) with
 *     deadlineLabel, one checkbox per task (sends the change), the form «Presentar subsanación» whose submit
 *     «Subsanar» is disabled with correctReason as visible text and accessible description while tasks are pending.
 *   - Form «Registrar requerimiento» (when the actions include require): «Descripción», «Fecha de recepción»,
 *     «Plazo de subsanación», «Tareas (una por línea)» and select «Entregable emitido» (default «El último emitido»,
 *     then each issued deliverable as «name · v{version}»); submit «Registrar requerimiento».
 *   - Form «Conceder licencia» (when the actions include grant): «Condiciones (una por línea)»; submit «Registrar
 *     licencia». Granted: list «Condiciones de la licencia».
 *   - List «Historial de requerimientos»: every requirement with status, dates and links «Versión emitida: name v1»
 *     and «Corrección: name v2» to the deliverables tab.
 *   - Read only (can_edit_project false): no forms, EDIT_REASON visible; task checkboxes disabled.
 *   - Errors: client validation next to the field (aria-invalid + description) without calling the API; a 422 with
 *     a field next to that field; any other error in a role="alert" notice with the server's message. Successes are
 *     announced in a role="status" notice.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { MunicipalScreen } from "@/components/municipal/MunicipalScreen";
import { ApiError } from "@/lib/api";
import { EDIT_REASON, PRESENT_UNAVAILABLE, type MunicipalApi, type MunicipalReading } from "@/lib/municipal";
import {
  API_CORRECTED,
  API_GRANTED,
  API_PRESENTED,
  API_REQUIREMENT,
  DRAFT_DOC,
  ISSUED_BASIC,
  ISSUED_GEOTECH,
  READ_ONLY,
  requirement,
} from "../../helpers/municipal-fixtures";

const CODE = "PRY-2026-001";
const TODAY = "2026-12-16";
const DELIVERABLES = [ISSUED_BASIC, ISSUED_GEOTECH, DRAFT_DOC];

function fakeApi(overrides: Partial<MunicipalApi> = {}): jest.Mocked<MunicipalApi> {
  return {
    get: jest.fn(),
    present: jest.fn(),
    require: jest.fn(),
    toggleTask: jest.fn(),
    correct: jest.fn(),
    grant: jest.fn(),
    ...overrides,
  } as jest.Mocked<MunicipalApi>;
}

function renderScreen(reading: MunicipalReading, api = fakeApi(), deliverables = DELIVERABLES) {
  const view = render(<MunicipalScreen code={CODE} reading={reading} deliverables={deliverables} today={TODAY} api={api} />);
  return { ...view, api, user: userEvent.setup() };
}

const form = (name: string) => screen.getByRole("form", { name });

describe("MunicipalScreen without procedure", () => {
  it("offers to present it with the expected response date prefilled", async () => {
    const api = fakeApi({ present: jest.fn().mockResolvedValue(API_PRESENTED) });
    const { user } = renderScreen({ procedure: null, can_present: true }, api);

    expect(screen.getByText(/Aún no se ha presentado el trámite/)).toBeInTheDocument();
    const date = within(form("Presentar trámite")).getByLabelText("Fecha prevista de respuesta");
    expect(date).toHaveValue("2027-01-15");
    await user.click(screen.getByRole("button", { name: "Presentar" }));

    expect(api.present).toHaveBeenCalledWith(CODE, "2027-01-15");
    expect(await screen.findByRole("status")).toHaveTextContent("Trámite presentado");
    expect(screen.getByText("Presentado", { selector: "span" })).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Presentar trámite" })).not.toBeInTheDocument();
  });

  it("validates the date next to the field without calling the API", async () => {
    const { user, api } = renderScreen({ procedure: null, can_present: true });
    const date = screen.getByLabelText("Fecha prevista de respuesta");
    fireEvent.change(date, { target: { value: "2026-12-01" } });
    await user.click(screen.getByRole("button", { name: "Presentar" }));

    expect(date).toHaveAttribute("aria-invalid", "true");
    expect(date).toHaveAccessibleDescription("La fecha prevista no puede ser anterior a hoy.");
    expect(date).toHaveFocus();
    expect(api.present).not.toHaveBeenCalled();
  });

  it("shows a server rejection in an alert", async () => {
    const api = fakeApi({
      present: jest.fn().mockRejectedValue(new ApiError(409, "project_paused", "El proyecto ya está en pausa.")),
    });
    const { user } = renderScreen({ procedure: null, can_present: true }, api);
    await user.click(screen.getByRole("button", { name: "Presentar" }));
    expect(await within(form("Presentar trámite")).findByRole("alert")).toHaveTextContent("El proyecto ya está en pausa.");
  });

  it("explains why it cannot be presented", () => {
    renderScreen({ procedure: null, can_present: false });
    expect(screen.getByText(PRESENT_UNAVAILABLE)).toBeInTheDocument();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });
});

describe("MunicipalScreen with a presented procedure", () => {
  it("shows the status, the authority wait and both forms", () => {
    renderScreen({ procedure: API_PRESENTED, can_present: false });
    const status = screen.getByRole("region", { name: "Estado del trámite" });
    expect(status).toHaveTextContent("Presentado");
    expect(status).toHaveTextContent("Presentado el 01/12/2026");
    expect(status).toHaveTextContent("Versión 1");
    expect(status).toHaveTextContent(/espera de la respuesta del ayuntamiento/);
    expect(status).toHaveTextContent("Respuesta prevista: 15/01/2027");
    expect(form("Registrar requerimiento")).toBeInTheDocument();
    expect(form("Conceder licencia")).toBeInTheDocument();
    expect(screen.getByText("Aún no hay requerimientos.")).toBeInTheDocument();
  });

  it("registers a requirement with its tasks and the chosen issued deliverable", async () => {
    const api = fakeApi({ require: jest.fn().mockResolvedValue(API_REQUIREMENT) });
    const { user } = renderScreen({ procedure: API_PRESENTED, can_present: false }, api);
    const requirementForm = form("Registrar requerimiento");
    const select = within(requirementForm).getByLabelText("Entregable emitido");
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "El último emitido",
      "Proyecto básico (ejemplo) · v1",
      "Estudio geotécnico (ejemplo) · v2",
    ]);

    await user.type(within(requirementForm).getByLabelText("Descripción"), "Falta la accesibilidad (ejemplo)");
    fireEvent.change(within(requirementForm).getByLabelText("Fecha de recepción"), { target: { value: "2026-12-10" } });
    fireEvent.change(within(requirementForm).getByLabelText("Plazo de subsanación"), { target: { value: "2027-01-09" } });
    await user.type(within(requirementForm).getByLabelText("Tareas (una por línea)"), "Memoria{Enter}{Enter} Plano ");
    await user.selectOptions(select, "DLV-EJ-006-2");
    await user.click(within(requirementForm).getByRole("button", { name: "Registrar requerimiento" }));

    expect(api.require).toHaveBeenCalledWith(CODE, {
      description: "Falta la accesibilidad (ejemplo)",
      received_on: "2026-12-10",
      due_on: "2027-01-09",
      tasks: ["Memoria", "Plano"],
      deliverable_id: "DLV-EJ-006-2",
    });
    expect(await screen.findByRole("region", { name: "Requerimiento abierto" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Requerimiento registrado");
  });

  it("without choosing a deliverable it sends none (the server takes the latest issued)", async () => {
    const api = fakeApi({ require: jest.fn().mockResolvedValue(API_REQUIREMENT) });
    const { user } = renderScreen({ procedure: API_PRESENTED, can_present: false }, api);
    const requirementForm = form("Registrar requerimiento");
    await user.type(within(requirementForm).getByLabelText("Descripción"), "x");
    fireEvent.change(within(requirementForm).getByLabelText("Fecha de recepción"), { target: { value: "2026-12-10" } });
    fireEvent.change(within(requirementForm).getByLabelText("Plazo de subsanación"), { target: { value: "2026-12-10" } });
    await user.type(within(requirementForm).getByLabelText("Tareas (una por línea)"), "Una");
    await user.click(within(requirementForm).getByRole("button", { name: "Registrar requerimiento" }));
    expect(api.require.mock.calls[0][1]).not.toHaveProperty("deliverable_id");
  });

  it("validates the requirement next to each field and focuses the first one", async () => {
    const { user, api } = renderScreen({ procedure: API_PRESENTED, can_present: false });
    const requirementForm = form("Registrar requerimiento");
    fireEvent.change(within(requirementForm).getByLabelText("Fecha de recepción"), { target: { value: "2026-12-10" } });
    fireEvent.change(within(requirementForm).getByLabelText("Plazo de subsanación"), { target: { value: "2026-12-01" } });
    await user.click(within(requirementForm).getByRole("button", { name: "Registrar requerimiento" }));

    const description = within(requirementForm).getByLabelText("Descripción");
    expect(description).toHaveAccessibleDescription("Describe lo que pide el ayuntamiento.");
    expect(description).toHaveFocus();
    expect(within(requirementForm).getByLabelText("Plazo de subsanación")).toHaveAccessibleDescription(
      "El plazo no puede ser anterior a la fecha de recepción.",
    );
    expect(within(requirementForm).getByLabelText("Tareas (una por línea)")).toHaveAccessibleDescription(
      "Añade al menos una tarea (una por línea).",
    );
    expect(api.require).not.toHaveBeenCalled();
  });

  it("puts a 409 without issued deliverable in the form's alert", async () => {
    const api = fakeApi({
      require: jest.fn().mockRejectedValue(new ApiError(409, "issued_deliverable_missing", "No hay ningún entregable emitido.")),
    });
    const { user } = renderScreen({ procedure: API_PRESENTED, can_present: false }, api, []);
    const requirementForm = form("Registrar requerimiento");
    await user.type(within(requirementForm).getByLabelText("Descripción"), "x");
    fireEvent.change(within(requirementForm).getByLabelText("Fecha de recepción"), { target: { value: "2026-12-10" } });
    fireEvent.change(within(requirementForm).getByLabelText("Plazo de subsanación"), { target: { value: "2026-12-10" } });
    await user.type(within(requirementForm).getByLabelText("Tareas (una por línea)"), "Una");
    await user.click(within(requirementForm).getByRole("button", { name: "Registrar requerimiento" }));
    expect(await within(requirementForm).findByRole("alert")).toHaveTextContent("No hay ningún entregable emitido.");
  });

  it("grants the license with one condition per line", async () => {
    const api = fakeApi({ grant: jest.fn().mockResolvedValue(API_GRANTED) });
    const { user } = renderScreen({ procedure: API_PRESENTED, can_present: false }, api);
    const licenseForm = form("Conceder licencia");
    await user.click(within(licenseForm).getByRole("button", { name: "Registrar licencia" }));
    expect(within(licenseForm).getByLabelText("Condiciones (una por línea)")).toHaveAccessibleDescription(
      "Añade al menos una condición (una por línea).",
    );
    expect(api.grant).not.toHaveBeenCalled();

    await user.type(within(licenseForm).getByLabelText("Condiciones (una por línea)"), "Fianza{Enter}Plazo de seis meses");
    await user.click(within(licenseForm).getByRole("button", { name: "Registrar licencia" }));

    expect(api.grant).toHaveBeenCalledWith(CODE, ["Fianza", "Plazo de seis meses"]);
    expect(await screen.findByRole("list", { name: "Condiciones de la licencia" })).toHaveTextContent(API_GRANTED.license_conditions[0]);
    expect(screen.getByRole("region", { name: "Estado del trámite" })).toHaveTextContent("Concedida el 20/01/2027");
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("a 422 naming the conditions goes next to the field", async () => {
    const api = fakeApi({
      grant: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", "El campo «conditions» no es válido.", "conditions")),
    });
    const { user } = renderScreen({ procedure: API_PRESENTED, can_present: false }, api);
    const licenseForm = form("Conceder licencia");
    await user.type(within(licenseForm).getByLabelText("Condiciones (una por línea)"), "Fianza");
    await user.click(within(licenseForm).getByRole("button", { name: "Registrar licencia" }));
    await waitFor(() =>
      expect(within(licenseForm).getByLabelText("Condiciones (una por línea)")).toHaveAccessibleDescription("El campo «conditions» no es válido."),
    );
  });
});

describe("MunicipalScreen with an open requirement", () => {
  const reading = { procedure: API_REQUIREMENT, can_present: false };

  it("shows the requirement, its deadline and its tasks", () => {
    renderScreen(reading);
    const open = screen.getByRole("region", { name: "Requerimiento abierto" });
    expect(open).toHaveTextContent(API_REQUIREMENT.requirements[0].description);
    expect(open).toHaveTextContent("Recibido el 10/12/2026");
    expect(open).toHaveTextContent("Plazo hasta el 09/01/2027 · Quedan 24 días");
    expect(within(open).getByRole("checkbox", { name: "Completar la memoria de accesibilidad (ejemplo)" })).toBeChecked();
    expect(within(open).getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" })).not.toBeChecked();
    expect(screen.queryByRole("form", { name: "Registrar requerimiento" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Conceder licencia" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Estado del trámite" })).not.toHaveTextContent("Respuesta prevista");
  });

  it("keeps «Subsanar» disabled with the reason while tasks are pending", () => {
    renderScreen(reading);
    const button = screen.getByRole("button", { name: "Subsanar" });
    expect(button).toBeDisabled();
    expect(button).toHaveAccessibleDescription("Marca todas las tareas como hechas antes de subsanar (falta 1).");
    expect(screen.getByText("Marca todas las tareas como hechas antes de subsanar (falta 1).")).toBeVisible();
  });

  it("marking a task sends it and enables «Subsanar» when all are done", async () => {
    const allDone = {
      ...API_REQUIREMENT,
      version: 4,
      requirements: [requirement({ tasks: requirement().tasks.map((t) => ({ ...t, done: true })) })],
    };
    const api = fakeApi({ toggleTask: jest.fn().mockResolvedValue(allDone) });
    const { user } = renderScreen(reading, api);

    await user.click(screen.getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" }));

    expect(api.toggleTask).toHaveBeenCalledWith(CODE, "REQ-EJ-001", "TSK-EJ-002", true);
    await waitFor(() => expect(screen.getByRole("button", { name: "Subsanar" })).toBeEnabled());
    expect(screen.getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" })).toBeChecked();
  });

  it("a failed task change is shown and the box keeps its value", async () => {
    const api = fakeApi({ toggleTask: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", "No tienes permiso.")) });
    const { user } = renderScreen(reading, api);
    await user.click(screen.getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" }));
    const open = screen.getByRole("region", { name: "Requerimiento abierto" });
    expect(await within(open).findByRole("alert")).toHaveTextContent("No tienes permiso.");
    expect(screen.getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" })).not.toBeChecked();
  });

  it("a second task change waits for the first one (no request is sent twice)", async () => {
    let finish: (value: typeof API_REQUIREMENT) => void = () => {};
    const api = fakeApi({ toggleTask: jest.fn(() => new Promise<typeof API_REQUIREMENT>((resolve) => (finish = resolve))) });
    const { user } = renderScreen(reading, api);
    const pending = screen.getByRole("checkbox", { name: "Corregir el plano de la planta baja (ejemplo)" });

    await user.click(pending);
    await user.click(screen.getByRole("checkbox", { name: "Completar la memoria de accesibilidad (ejemplo)" }));

    expect(api.toggleTask).toHaveBeenCalledTimes(1);
    expect(pending).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: "Completar la memoria de accesibilidad (ejemplo)" })).toBeChecked();
    finish(API_REQUIREMENT);
    await waitFor(() => expect(api.toggleTask).toHaveBeenCalledTimes(1));
  });

  it("an overdue deadline says so", () => {
    renderScreen({ procedure: { ...API_REQUIREMENT, requirements: [requirement({ due_on: "2026-12-14" })] }, can_present: false });
    expect(screen.getByRole("region", { name: "Requerimiento abierto" })).toHaveTextContent("Plazo hasta el 14/12/2026 · Venció hace 2 días");
  });

  it("presents the correction with the expected response date", async () => {
    const allDone = { ...API_REQUIREMENT, requirements: [requirement({ tasks: requirement().tasks.map((t) => ({ ...t, done: true })) })] };
    const api = fakeApi({ correct: jest.fn().mockResolvedValue(API_CORRECTED) });
    const { user } = renderScreen({ procedure: allDone, can_present: false }, api);
    const correction = form("Presentar subsanación");
    expect(within(correction).getByLabelText("Fecha prevista de respuesta")).toHaveValue("2027-01-15");

    await user.click(within(correction).getByRole("button", { name: "Subsanar" }));

    expect(api.correct).toHaveBeenCalledWith(CODE, "REQ-EJ-001", "2027-01-15");
    expect(await screen.findByRole("status")).toHaveTextContent("Subsanación presentada");
    expect(screen.queryByRole("region", { name: "Requerimiento abierto" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Estado del trámite" })).toHaveTextContent("Subsanado");
  });
});

describe("MunicipalScreen expected answer", () => {
  it("is not shown when the server does not know it", () => {
    renderScreen({ procedure: { ...API_CORRECTED, expected_answer: null }, can_present: false });
    expect(screen.getByRole("region", { name: "Estado del trámite" })).not.toHaveTextContent("Respuesta prevista");
  });

  it("is shown again after presenting the correction", async () => {
    const allDone = { ...API_REQUIREMENT, requirements: [requirement({ tasks: requirement().tasks.map((t) => ({ ...t, done: true })) })] };
    const api = fakeApi({ correct: jest.fn().mockResolvedValue({ ...API_CORRECTED, expected_answer: "2027-02-01" }) });
    const { user } = renderScreen({ procedure: allDone, can_present: false }, api);

    await user.click(within(form("Presentar subsanación")).getByRole("button", { name: "Subsanar" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Subsanación presentada");
    expect(screen.getByRole("region", { name: "Estado del trámite" })).toHaveTextContent("Respuesta prevista: 01/02/2027");
  });
});

describe("MunicipalScreen history and links", () => {
  it("lists every requirement with links to the issued version and the correction", () => {
    renderScreen({ procedure: API_GRANTED, can_present: false });
    const history = screen.getByRole("list", { name: "Historial de requerimientos" });
    expect(within(history).getAllByRole("listitem")).toHaveLength(1);
    expect(history).toHaveTextContent("Subsanado el 18/12/2026");
    expect(within(history).getByRole("link", { name: "Versión emitida: Proyecto básico (ejemplo) v1" })).toHaveAttribute(
      "href",
      `/projects/${CODE}/deliverables`,
    );
    expect(within(history).getByRole("link", { name: "Corrección: Proyecto básico (ejemplo) v2" })).toHaveAttribute(
      "href",
      `/projects/${CODE}/deliverables`,
    );
  });

  it("names an unknown deliverable generically", () => {
    renderScreen({ procedure: API_GRANTED, can_present: false }, fakeApi(), []);
    expect(screen.getByRole("link", { name: "Versión emitida: Entregable v1" })).toBeInTheDocument();
  });
});

describe("MunicipalScreen read only", () => {
  it("hides the forms, says why and disables the tasks", () => {
    renderScreen({ procedure: { ...API_REQUIREMENT, permissions: READ_ONLY }, can_present: false });
    expect(screen.getByText(EDIT_REASON)).toBeInTheDocument();
    for (const box of screen.getAllByRole("checkbox")) expect(box).toBeDisabled();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("a presented procedure read only offers no forms", () => {
    renderScreen({ procedure: { ...API_PRESENTED, permissions: READ_ONLY }, can_present: false });
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
    expect(screen.getByText(EDIT_REASON)).toBeInTheDocument();
  });
});

describe("MunicipalScreen accessibility", () => {
  it.each([
    ["without procedure", { procedure: null, can_present: true }],
    ["presented", { procedure: API_PRESENTED, can_present: false }],
    ["with an open requirement", { procedure: API_REQUIREMENT, can_present: false }],
    ["granted", { procedure: API_GRANTED, can_present: false }],
  ])("has no violations %s", async (_, reading) => {
    const { container } = renderScreen(reading as MunicipalReading);
    expect(await axe(container)).toHaveNoViolations();
  });
});
