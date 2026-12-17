/**
 * RGB-39 contract of `@/components/risks/RisksScreen` (risks, issues and the proposals from alerts):
 *   <RisksScreen code risks decisions members alerts today? api? />
 *     risks: Risk[], decisions: Decision[], members: Member[] (from `@/lib/members`), alerts: Alert[] | null (from
 *     `@/lib/alerts-api`; null = they could not be loaded), today: ISO date (defaults to the local date),
 *     api: RisksApi (from `@/lib/risks`; defaults to risksApiFor(code)).
 *   Suggested split: components/risks/{RisksScreen,RiskTable,NewRiskForm,RiskDetail,ActiveAlerts,DecisionsRegister}.tsx.
 *
 *   - Table «Riesgos e incidencias del proyecto» (inside an overflow-x-auto wrapper): columns Tipo, Descripción,
 *     Impacto, Propietario, Revisión, Estado. The description is a button (classes wrap-anywhere and min-w-48) that
 *     opens the detail; the owner is the member's email or «Sin propietario»; the review date is dd/mm/aaaa or «—».
 *     Empty: «Aún no hay riesgos ni incidencias. Registra el primero con el formulario de abajo.»
 *   - Form «Nuevo riesgo o incidencia»: selects «Tipo» (Riesgo by default), «Impacto» (Medio by default) and
 *     «Propietario» (placeholder «Elige a una persona», non-revoked members by email), textareas «Descripción» and
 *     «Respuesta», date «Fecha de revisión»; submit «Registrar»; success notice «Registro creado».
 *   - Detail: region «Detalle del riesgo o la incidencia» (focusable, takes the focus when opened from the table),
 *     h2 «Riesgo: …» / «Incidencia: …» (wrap-anywhere), «v{version} · {estado}». Form «Editar riesgo o incidencia»
 *     (same fields but Tipo, submit «Guardar cambios», notice «Cambios guardados», PATCH of the changed fields only,
 *     a cleared response or date is null) only when permissions.can_edit; otherwise lockReason or EDIT_REASON.
 *     «Ver la incidencia enlazada» / «Ver el riesgo de origen» open the linked item.
 *   - One button per validActions(kind, status): enabled only if in permissions.actions (and, for «Aceptar», with an
 *     owner); otherwise disabled with the reason as visible text and accessible description. «Descartar» opens group
 *     «Descartar el riesgo propuesto» (textarea «Motivo del descarte», «Confirmar descarte», «Cancelar»); «Cerrar»
 *     opens group «Confirmar cierre» («Una vez cerrado no se podrá reabrir.», «Confirmar cierre», «Cancelar»);
 *     «Ha ocurrido» opens group «Confirmar que ha ocurrido» (says an issue linked will be created; «Confirmar»,
 *     «Cancelar») and afterwards reloads the list (api.list). Success notice «Registro actualizado».
 *   - List «Alertas activas de la ficha»: message per alert and «Proponer riesgo», disabled with «Ya hay un riesgo
 *     propuesto o abierto para esta alerta.» when one exists; the proposal joins the table and its detail opens with
 *     notice «Riesgo propuesto». Empty: «No hay alertas activas en la ficha.»; null: «No se pudieron cargar las alertas
 *     de la ficha.»
 *   - Errors: 422 with a field next to that field (aria-invalid + accessible description); 403/404/409 and 422 without
 *     field in a role="alert" notice with the server's message. The second click of a double click (event.detail >= 2)
 *     never fires an action, and a pending request is not sent twice.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { RisksScreen } from "@/components/risks/RisksScreen";
import { ApiError } from "@/lib/api";
import type { Alert } from "@/lib/alerts-api";
import { ACTION_REASONS, EDIT_REASON, OWNER_REQUIRED_TO_ACCEPT, type Decision, type Risk, type RisksApi } from "@/lib/risks";
import {
  ALERTS,
  API_ISSUE_FROM_RISK,
  API_ISSUE_OPEN,
  API_RISK_DISMISSED,
  API_RISK_OCCURRED,
  API_RISK_OPEN,
  API_RISK_PROPOSED,
  MEMBERS,
  risk,
} from "../../helpers/risk-fixtures";

const CODE = "PRY-2026-001";
const TODAY = "2026-12-16";
const TABLE = "Riesgos e incidencias del proyecto";
const CREATE_FORM = "Nuevo riesgo o incidencia";
const EDIT_FORM = "Editar riesgo o incidencia";
const DETAIL = "Detalle del riesgo o la incidencia";
const ALERTS_LIST = "Alertas activas de la ficha";

function fakeApi(overrides: Partial<{ [K in keyof RisksApi]: jest.Mock }> = {}) {
  return {
    list: jest.fn().mockResolvedValue([]),
    create: jest.fn().mockResolvedValue(API_RISK_OPEN),
    proposeFromAlert: jest.fn().mockResolvedValue(API_RISK_PROPOSED),
    edit: jest.fn().mockResolvedValue(API_RISK_OPEN),
    transition: jest.fn().mockResolvedValue(API_RISK_OPEN),
    listDecisions: jest.fn().mockResolvedValue([]),
    recordDecision: jest.fn(),
    members: jest.fn().mockResolvedValue(MEMBERS),
    alerts: jest.fn().mockResolvedValue(ALERTS),
    ...overrides,
  };
}

function setup(risks: Risk[], api = fakeApi(), { alerts = ALERTS as Alert[] | null, decisions = [] as Decision[] } = {}) {
  const user = userEvent.setup();
  const view = render(
    <RisksScreen
      code={CODE}
      risks={risks}
      decisions={decisions}
      members={MEMBERS}
      alerts={alerts}
      today={TODAY}
      api={api as unknown as RisksApi}
    />,
  );
  return { user, api, ...view };
}

const table = () => screen.getByRole("table", { name: TABLE });
function row(text: string): HTMLElement {
  const found = within(table())
    .getAllByRole("row")
    .find((r) => r.textContent?.includes(text));
  if (!found) throw new Error(`no row with ${text}`);
  return found;
}
const detail = () => screen.getByRole("region", { name: DETAIL });
const createForm = () => screen.getByRole("form", { name: CREATE_FORM });

async function open(user: ReturnType<typeof userEvent.setup>, item: Risk) {
  await user.click(within(table()).getAllByRole("button", { name: item.description })[0]);
  return detail();
}

describe("risks table", () => {
  it("shows kind, description, impact, owner, review date and status in words", () => {
    setup([API_RISK_OPEN, API_RISK_PROPOSED, API_ISSUE_OPEN, API_RISK_DISMISSED]);
    const headers = within(table()).getAllByRole("columnheader").map((h) => h.textContent?.trim());
    expect(headers).toEqual(["Tipo", "Descripción", "Impacto", "Propietario", "Revisión", "Estado"]);
    const open = row(API_RISK_OPEN.description);
    for (const text of ["Riesgo", "Alto", "arquitecta@ejemplo.example", "15/01/2027", "Abierto"]) expect(open).toHaveTextContent(text);
    const proposed = row(API_RISK_PROPOSED.description);
    for (const text of ["Medio", "Sin propietario", "—", "Propuesto"]) expect(proposed).toHaveTextContent(text);
    const issue = row(API_ISSUE_OPEN.description);
    for (const text of ["Incidencia", "tecnico@ejemplo.example", "20/12/2026", "Abierto"]) expect(issue).toHaveTextContent(text);
    const dismissed = row(API_RISK_DISMISSED.description);
    for (const text of ["Bajo", "Descartado"]) expect(dismissed).toHaveTextContent(text);
  });

  it("an empty register says so", () => {
    setup([]);
    expect(screen.getByText("Aún no hay riesgos ni incidencias. Registra el primero con el formulario de abajo.")).toBeInTheDocument();
  });

  it("clicking a description opens its detail, moves the focus there and shows only that item", async () => {
    const { user } = setup([API_RISK_OPEN, API_ISSUE_OPEN]);
    const panel = await open(user, API_ISSUE_OPEN);
    expect(panel).toHaveFocus();
    expect(within(panel).getByRole("heading", { level: 2, name: `Incidencia: ${API_ISSUE_OPEN.description}` })).toBeInTheDocument();
    expect(within(panel).getByText("v1 · Abierto")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2, name: `Riesgo: ${API_RISK_OPEN.description}` })).not.toBeInTheDocument();
  });
});

describe("creating a risk or an issue", () => {
  it("offers the non-revoked members as owners and defaults to a medium-impact risk", () => {
    setup([]);
    const form = createForm();
    expect(within(form).getByLabelText("Tipo")).toHaveDisplayValue("Riesgo");
    expect(within(form).getByLabelText("Impacto")).toHaveDisplayValue("Medio");
    const owners = within(within(form).getByLabelText("Propietario")).getAllByRole("option").map((o) => o.textContent);
    expect(owners).toEqual(["Elige a una persona", "arquitecta@ejemplo.example", "tecnico@ejemplo.example"]);
  });

  it("validates in the client before calling the API", async () => {
    const { user, api } = setup([]);
    const form = createForm();
    await user.click(within(form).getByRole("button", { name: "Registrar" }));
    expect(within(form).getByText("La descripción es obligatoria.")).toBeInTheDocument();
    expect(within(form).getByText("El propietario es obligatorio.")).toBeInTheDocument();
    expect(within(form).getByLabelText("Descripción")).toHaveAttribute("aria-invalid", "true");
    expect(api.create).not.toHaveBeenCalled();
  });

  it("sends the trimmed input, adds the item to the table and opens its detail", async () => {
    const created = risk({ id: "RSK-NEW", kind: "issue", description: "Grieta en el muro (ejemplo)", owner_id: "MEM-EJ-002" });
    const api = fakeApi({ create: jest.fn().mockResolvedValue(created) });
    const { user } = setup([], api);
    const form = createForm();
    await user.selectOptions(within(form).getByLabelText("Tipo"), "Incidencia");
    await user.type(within(form).getByLabelText("Descripción"), "  Grieta en el muro (ejemplo)  ");
    await user.selectOptions(within(form).getByLabelText("Impacto"), "Alto");
    await user.selectOptions(within(form).getByLabelText("Propietario"), "tecnico@ejemplo.example");
    fireEvent.change(within(form).getByLabelText("Fecha de revisión"), { target: { value: "2027-01-15" } });
    await user.click(within(form).getByRole("button", { name: "Registrar" }));
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(CODE, {
        kind: "issue",
        description: "Grieta en el muro (ejemplo)",
        impact: "high",
        owner_id: "MEM-EJ-002",
        response: null,
        review_on: "2027-01-15",
      }),
    );
    expect(await within(form).findByText("Registro creado")).toBeInTheDocument();
    expect(table()).toHaveTextContent("Grieta en el muro (ejemplo)");
    expect(within(detail()).getByRole("heading", { level: 2, name: "Incidencia: Grieta en el muro (ejemplo)" })).toBeInTheDocument();
  });

  it("a 422 with a field shows the server's message next to that field", async () => {
    const message = "El campo «Propietario» no es válido: no es un miembro del estudio.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "owner_id")) });
    const { user } = setup([], api);
    const form = createForm();
    await user.type(within(form).getByLabelText("Descripción"), "Riesgo (ejemplo)");
    await user.selectOptions(within(form).getByLabelText("Propietario"), "arquitecta@ejemplo.example");
    await user.click(within(form).getByRole("button", { name: "Registrar" }));
    const owner = within(form).getByLabelText("Propietario");
    await waitFor(() => expect(owner).toHaveAttribute("aria-invalid", "true"));
    expect(owner).toHaveAccessibleDescription(expect.stringContaining(message));
    expect(within(form).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a 403 shows the server's message in an alert", async () => {
    const message = "No tienes permiso para modificar los riesgos ni las decisiones de este proyecto. Pueden hacerlo: Gerencia.";
    const api = fakeApi({ create: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", message)) });
    const { user } = setup([], api);
    const form = createForm();
    await user.type(within(form).getByLabelText("Descripción"), "Riesgo (ejemplo)");
    await user.selectOptions(within(form).getByLabelText("Propietario"), "arquitecta@ejemplo.example");
    await user.click(within(form).getByRole("button", { name: "Registrar" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
  });

  it("a pending creation is not sent twice", async () => {
    const api = fakeApi({ create: jest.fn(() => new Promise(() => {})) });
    const { user } = setup([], api);
    const form = createForm();
    await user.type(within(form).getByLabelText("Descripción"), "Riesgo (ejemplo)");
    await user.selectOptions(within(form).getByLabelText("Propietario"), "arquitecta@ejemplo.example");
    const submit = within(form).getByRole("button", { name: "Registrar" });
    await user.click(submit);
    fireEvent.click(submit);
    fireEvent.submit(form);
    expect(api.create).toHaveBeenCalledTimes(1);
  });
});

describe("detail and edition", () => {
  it("edits only the changed fields; a cleared response is null", async () => {
    const edited = risk({ impact: "low", response: null, version: 2 });
    const api = fakeApi({ edit: jest.fn().mockResolvedValue(edited) });
    const { user } = setup([API_RISK_OPEN], api);
    const panel = await open(user, API_RISK_OPEN);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    expect(within(form).getByLabelText("Descripción")).toHaveValue(API_RISK_OPEN.description);
    expect(within(form).getByLabelText("Propietario")).toHaveDisplayValue("arquitecta@ejemplo.example");
    expect(within(form).getByLabelText("Fecha de revisión")).toHaveValue("2027-01-15");
    await user.selectOptions(within(form).getByLabelText("Impacto"), "Bajo");
    await user.clear(within(form).getByLabelText("Respuesta"));
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(api.edit).toHaveBeenCalledWith(CODE, API_RISK_OPEN.id, { impact: "low", response: null }));
    expect(await within(panel).findByText("Cambios guardados")).toBeInTheDocument();
    expect(within(panel).getByText("v2 · Abierto")).toBeInTheDocument();
    expect(row(API_RISK_OPEN.description)).toHaveTextContent("Bajo");
  });

  it("validates the edited fields before calling the API", async () => {
    const { user, api } = setup([API_RISK_OPEN]);
    const panel = await open(user, API_RISK_OPEN);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.clear(within(form).getByLabelText("Descripción"));
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(within(form).getByText("La descripción es obligatoria.")).toBeInTheDocument();
    expect(api.edit).not.toHaveBeenCalled();
  });

  it("a 404 on save is an alert with the server's message", async () => {
    const message = "No existe el riesgo o la incidencia indicada en este proyecto.";
    const api = fakeApi({ edit: jest.fn().mockRejectedValue(new ApiError(404, "risk_not_found", message)) });
    const { user } = setup([API_RISK_OPEN], api);
    const panel = await open(user, API_RISK_OPEN);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.selectOptions(within(form).getByLabelText("Impacto"), "Bajo");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent(message);
  });

  it("without permission it is read only: the reasons are visible and every action is disabled with its reason", async () => {
    const readOnly = risk({ permissions: { can_edit: false, actions: [] } });
    const { user } = setup([readOnly]);
    const panel = await open(user, readOnly);
    expect(within(panel).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    expect(within(panel).getByText(EDIT_REASON)).toBeInTheDocument();
    for (const text of ["Alto", "arquitecta@ejemplo.example", "15/01/2027", "Adelantar la documentación al ayuntamiento (ejemplo)."]) {
      expect(within(panel).getByText(text)).toBeInTheDocument();
    }
    const close = within(panel).getByRole("button", { name: "Cerrar" });
    const occur = within(panel).getByRole("button", { name: "Ha ocurrido" });
    expect(close).toBeDisabled();
    expect(occur).toBeDisabled();
    expect(close).toHaveAccessibleDescription(ACTION_REASONS.close);
    expect(occur).toHaveAccessibleDescription(ACTION_REASONS.occur);
    expect(within(panel).getByText(ACTION_REASONS.close)).toBeVisible();
  });

  it("a dismissed risk is locked with the reason and shows why it was dismissed", async () => {
    const { user } = setup([API_RISK_DISMISSED]);
    const panel = await open(user, API_RISK_DISMISSED);
    expect(within(panel).getByText("v2 · Descartado")).toBeInTheDocument();
    expect(within(panel).getByText(/no se puede modificar/)).toBeInTheDocument();
    expect(within(panel).getByText("Ya está cubierto por el contrato (ejemplo).")).toBeInTheDocument();
    expect(within(panel).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
    for (const name of ["Aceptar", "Descartar", "Cerrar", "Ha ocurrido"]) {
      expect(within(panel).queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("an occurred risk and its issue link to each other", async () => {
    const { user } = setup([API_RISK_OCCURRED, API_ISSUE_FROM_RISK]);
    let panel = await open(user, API_RISK_OCCURRED);
    expect(within(panel).getByRole("heading", { level: 2, name: `Riesgo: ${API_RISK_OCCURRED.description}` })).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Ver la incidencia enlazada" }));
    panel = detail();
    expect(within(panel).getByRole("heading", { level: 2, name: `Incidencia: ${API_ISSUE_FROM_RISK.description}` })).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Ver el riesgo de origen" }));
    expect(within(detail()).getByRole("heading", { level: 2, name: `Riesgo: ${API_RISK_OCCURRED.description}` })).toBeInTheDocument();
  });
});

describe("transitions according to the server's permissions", () => {
  it("a proposal without owner cannot be accepted yet; once owned it can, and it opens", async () => {
    const owned = { ...API_RISK_PROPOSED, owner_id: "MEM-EJ-001", version: 2 };
    const accepted = risk({ ...owned, status: "open", version: 3 });
    const api = fakeApi({ edit: jest.fn().mockResolvedValue(owned), transition: jest.fn().mockResolvedValue(accepted) });
    const { user } = setup([API_RISK_PROPOSED], api);
    const panel = await open(user, API_RISK_PROPOSED);
    const accept = within(panel).getByRole("button", { name: "Aceptar" });
    expect(accept).toBeDisabled();
    expect(accept).toHaveAccessibleDescription(OWNER_REQUIRED_TO_ACCEPT);
    expect(within(panel).getByRole("button", { name: "Descartar" })).toBeEnabled();
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.selectOptions(within(form).getByLabelText("Propietario"), "arquitecta@ejemplo.example");
    await user.click(within(form).getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(api.edit).toHaveBeenCalledWith(CODE, API_RISK_PROPOSED.id, { owner_id: "MEM-EJ-001" }));
    await waitFor(() => expect(within(panel).getByRole("button", { name: "Aceptar" })).toBeEnabled());
    await user.click(within(panel).getByRole("button", { name: "Aceptar" }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, API_RISK_PROPOSED.id, { action: "accept" }));
    expect(await within(panel).findByText("Registro actualizado")).toBeInTheDocument();
    expect(within(panel).getByText("v3 · Abierto")).toBeInTheDocument();
    expect(row(API_RISK_PROPOSED.description)).toHaveTextContent("Abierto");
  });

  it("dismissing asks for a mandatory reason and leaves the risk dismissed and locked", async () => {
    const dismissed = { ...API_RISK_PROPOSED, status: "dismissed" as const, dismissal_reason: "No aplica (ejemplo).", version: 2, permissions: { can_edit: false, actions: [] } };
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(dismissed) });
    const { user } = setup([API_RISK_PROPOSED], api);
    const panel = await open(user, API_RISK_PROPOSED);
    await user.click(within(panel).getByRole("button", { name: "Descartar" }));
    const group = within(panel).getByRole("group", { name: "Descartar el riesgo propuesto" });
    await user.click(within(group).getByRole("button", { name: "Confirmar descarte" }));
    expect(within(group).getByText("El motivo es obligatorio.")).toBeInTheDocument();
    expect(api.transition).not.toHaveBeenCalled();
    await user.type(within(group).getByLabelText("Motivo del descarte"), "  No aplica (ejemplo).  ");
    await user.click(within(group).getByRole("button", { name: "Confirmar descarte" }));
    await waitFor(() =>
      expect(api.transition).toHaveBeenCalledWith(CODE, API_RISK_PROPOSED.id, { action: "dismiss", reason: "No aplica (ejemplo)." }),
    );
    expect(await within(panel).findByText("v2 · Descartado")).toBeInTheDocument();
    expect(within(panel).getByText(/no se puede modificar/)).toBeInTheDocument();
    expect(within(panel).queryByRole("form", { name: EDIT_FORM })).not.toBeInTheDocument();
  });

  it("cancelling the dismissal does not call the API", async () => {
    const { user, api } = setup([API_RISK_PROPOSED]);
    const panel = await open(user, API_RISK_PROPOSED);
    await user.click(within(panel).getByRole("button", { name: "Descartar" }));
    await user.click(within(panel).getByRole("button", { name: "Cancelar" }));
    expect(within(panel).queryByRole("group", { name: "Descartar el riesgo propuesto" })).not.toBeInTheDocument();
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("a 422 on the reason is shown next to the reason", async () => {
    const message = "El campo «Motivo» no es válido: admite como máximo 1000 caracteres.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "reason")) });
    const { user } = setup([API_RISK_PROPOSED], api);
    const panel = await open(user, API_RISK_PROPOSED);
    await user.click(within(panel).getByRole("button", { name: "Descartar" }));
    const group = within(panel).getByRole("group", { name: "Descartar el riesgo propuesto" });
    await user.type(within(group).getByLabelText("Motivo del descarte"), "Motivo (ejemplo)");
    await user.click(within(group).getByRole("button", { name: "Confirmar descarte" }));
    const reason = within(group).getByLabelText("Motivo del descarte");
    await waitFor(() => expect(reason).toHaveAttribute("aria-invalid", "true"));
    expect(reason).toHaveAccessibleDescription(expect.stringContaining(message));
  });

  it("closing asks for confirmation because it cannot be reopened", async () => {
    const closed = { ...API_ISSUE_OPEN, status: "closed" as const, version: 2, permissions: { can_edit: false, actions: [] } };
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(closed) });
    const { user } = setup([API_ISSUE_OPEN], api);
    const panel = await open(user, API_ISSUE_OPEN);
    expect(within(panel).queryByRole("button", { name: "Ha ocurrido" })).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    const group = within(panel).getByRole("group", { name: "Confirmar cierre" });
    expect(group).toHaveTextContent("Una vez cerrado no se podrá reabrir.");
    expect(api.transition).not.toHaveBeenCalled();
    await user.click(within(group).getByRole("button", { name: "Confirmar cierre" }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, API_ISSUE_OPEN.id, { action: "close" }));
    expect(await within(panel).findByText("v2 · Cerrado")).toBeInTheDocument();
  });

  it("«Ha ocurrido» confirms, reloads the register and links the new issue", async () => {
    const closed = { ...API_RISK_OPEN, status: "closed" as const, issue_id: "RSK-NEW-ISSUE", version: 2, permissions: { can_edit: false, actions: [] } };
    const issue = risk({ id: "RSK-NEW-ISSUE", kind: "issue", from_risk_id: API_RISK_OPEN.id });
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(closed), list: jest.fn().mockResolvedValue([closed, issue]) });
    const { user } = setup([API_RISK_OPEN], api);
    const panel = await open(user, API_RISK_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Ha ocurrido" }));
    const group = within(panel).getByRole("group", { name: "Confirmar que ha ocurrido" });
    expect(group).toHaveTextContent(/se creará una incidencia enlazada/);
    await user.click(within(group).getByRole("button", { name: "Confirmar" }));
    await waitFor(() => expect(api.transition).toHaveBeenCalledWith(CODE, API_RISK_OPEN.id, { action: "occur" }));
    await waitFor(() => expect(api.list).toHaveBeenCalledWith(CODE));
    await waitFor(() => expect(within(table()).getAllByRole("row").some((r) => r.textContent?.includes("Incidencia"))).toBe(true));
    expect(within(detail()).getByText("v2 · Cerrado")).toBeInTheDocument();
    await user.click(within(detail()).getByRole("button", { name: "Ver la incidencia enlazada" }));
    expect(within(detail()).getByRole("heading", { level: 2, name: `Incidencia: ${API_RISK_OPEN.description}` })).toBeInTheDocument();
  });

  it("a 409 on a transition is an alert and the item keeps its status", async () => {
    const message = "No se puede aceptar un elemento en estado «Abierto»: esa transición no está permitida.";
    const owned = { ...API_RISK_PROPOSED, owner_id: "MEM-EJ-001" };
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(409, "invalid_transition", message)) });
    const { user } = setup([owned], api);
    const panel = await open(user, owned);
    await user.click(within(panel).getByRole("button", { name: "Aceptar" }));
    expect(await within(panel).findByRole("alert")).toHaveTextContent(message);
    expect(within(panel).getByText("v1 · Propuesto")).toBeInTheDocument();
  });

  it("the second click of a double click never fires a transition", async () => {
    const owned = { ...API_RISK_PROPOSED, owner_id: "MEM-EJ-001" };
    const { user, api } = setup([owned]);
    const panel = await open(user, owned);
    fireEvent.click(within(panel).getByRole("button", { name: "Aceptar" }), { detail: 2 });
    expect(api.transition).not.toHaveBeenCalled();
    fireEvent.click(within(panel).getByRole("button", { name: "Aceptar" }), { detail: 1 });
    await waitFor(() => expect(api.transition).toHaveBeenCalledTimes(1));
  });

  it("the second click of a double click on «Confirmar cierre» does not close", async () => {
    const { user, api } = setup([API_ISSUE_OPEN]);
    const panel = await open(user, API_ISSUE_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    fireEvent.click(within(panel).getByRole("button", { name: "Confirmar cierre" }), { detail: 2 });
    expect(api.transition).not.toHaveBeenCalled();
  });
});

describe("proposing a risk from an active alert", () => {
  const list = () => screen.getByRole("list", { name: ALERTS_LIST });
  function alertItem(message: string) {
    const found = within(list())
      .getAllByRole("listitem")
      .find((item) => item.textContent?.includes(message));
    if (!found) throw new Error(`no alert ${message}`);
    return found;
  }

  it("lists the active alerts; one that already has a pending risk cannot be proposed again", () => {
    setup([API_RISK_PROPOSED]);
    expect(within(list()).getAllByRole("listitem")).toHaveLength(2);
    const pending = within(alertItem(ALERTS[0].message)).getByRole("button", { name: "Proponer riesgo" });
    expect(pending).toBeDisabled();
    expect(pending).toHaveAccessibleDescription("Ya hay un riesgo propuesto o abierto para esta alerta.");
    expect(within(alertItem(ALERTS[1].message)).getByRole("button", { name: "Proponer riesgo" })).toBeEnabled();
  });

  it("an alert whose risk was dismissed can be proposed again", () => {
    setup([{ ...API_RISK_DISMISSED, origin_alert: ALERTS[0].code }]);
    expect(within(alertItem(ALERTS[0].message)).getByRole("button", { name: "Proponer riesgo" })).toBeEnabled();
  });

  it("proposing creates a proposed risk, opens it and accepts nothing on its own", async () => {
    const proposed = risk({
      id: "RSK-FLOOD",
      status: "proposed",
      description: ALERTS[1].message,
      impact: "low",
      owner_id: null,
      origin_alert: "flood_zone",
    });
    const api = fakeApi({ proposeFromAlert: jest.fn().mockResolvedValue(proposed) });
    const { user } = setup([API_RISK_PROPOSED], api);
    await user.click(within(alertItem(ALERTS[1].message)).getByRole("button", { name: "Proponer riesgo" }));
    await waitFor(() => expect(api.proposeFromAlert).toHaveBeenCalledWith(CODE, "flood_zone"));
    expect(await screen.findByText("Riesgo propuesto")).toBeInTheDocument();
    expect(row(ALERTS[1].message)).toHaveTextContent("Propuesto");
    const panel = detail();
    expect(within(panel).getByRole("heading", { level: 2, name: `Riesgo: ${ALERTS[1].message}` })).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Aceptar" })).toBeDisabled();
    expect(within(alertItem(ALERTS[1].message)).getByRole("button", { name: "Proponer riesgo" })).toBeDisabled();
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("a 409 alert_already_proposed is an alert with the server's message", async () => {
    const message = "Esta alerta ya tiene un riesgo propuesto o abierto en el proyecto: revísalo en el registro en lugar de proponer otro.";
    const api = fakeApi({ proposeFromAlert: jest.fn().mockRejectedValue(new ApiError(409, "alert_already_proposed", message)) });
    const { user } = setup([], api);
    await user.click(within(alertItem(ALERTS[1].message)).getByRole("button", { name: "Proponer riesgo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("a 422 without field (unknown_alert) is an alert too", async () => {
    const message = "La alerta indicada no está vigente en este proyecto: no se puede proponer un riesgo a partir de ella.";
    const api = fakeApi({ proposeFromAlert: jest.fn().mockRejectedValue(new ApiError(422, "unknown_alert", message)) });
    const { user } = setup([], api);
    await user.click(within(alertItem(ALERTS[0].message)).getByRole("button", { name: "Proponer riesgo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("the second click of a double click does not propose", () => {
    const { api } = setup([]);
    fireEvent.click(within(alertItem(ALERTS[1].message)).getByRole("button", { name: "Proponer riesgo" }), { detail: 2 });
    expect(api.proposeFromAlert).not.toHaveBeenCalled();
  });

  it("without alerts it says so; when they could not be loaded, too", () => {
    const { unmount } = setup([], fakeApi(), { alerts: [] });
    expect(screen.getByText("No hay alertas activas en la ficha.")).toBeInTheDocument();
    unmount();
    setup([], fakeApi(), { alerts: null });
    expect(screen.getByText("No se pudieron cargar las alertas de la ficha.")).toBeInTheDocument();
  });
});

// Found by the Tester in the build: the focus fell to <body> whenever the focused control disappeared, and the second
// click of a double click on a submit button sent the form again once the first request had finished.
describe("keyboard focus and repeated clicks", () => {
  it("«Descartar» moves the focus to the reason and «Cancelar» brings it back to «Descartar»", async () => {
    const { user } = setup([API_RISK_PROPOSED]);
    const panel = await open(user, API_RISK_PROPOSED);
    await user.click(within(panel).getByRole("button", { name: "Descartar" }));
    expect(within(panel).getByLabelText("Motivo del descarte")).toHaveFocus();
    await user.click(within(panel).getByRole("button", { name: "Cancelar" }));
    expect(within(panel).getByRole("button", { name: "Descartar" })).toHaveFocus();
  });

  it("«Cerrar» moves the focus to its confirmation and Escape closes it, back on «Cerrar»", async () => {
    const { user, api } = setup([API_ISSUE_OPEN]);
    const panel = await open(user, API_ISSUE_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    expect(within(panel).getByRole("button", { name: "Confirmar cierre" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(within(panel).queryByRole("group", { name: "Confirmar cierre" })).not.toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Cerrar" })).toHaveFocus();
    expect(api.transition).not.toHaveBeenCalled();
  });

  it("«Ha ocurrido» moves the focus to «Confirmar»", async () => {
    const { user } = setup([API_RISK_OPEN]);
    const panel = await open(user, API_RISK_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Ha ocurrido" }));
    expect(within(panel).getByRole("button", { name: "Confirmar" })).toHaveFocus();
  });

  it("after a transition the focus goes to the notice of its result", async () => {
    const closed = { ...API_ISSUE_OPEN, status: "closed" as const, version: 2, permissions: { can_edit: false, actions: [] } };
    const api = fakeApi({ transition: jest.fn().mockResolvedValue(closed) });
    const { user } = setup([API_ISSUE_OPEN], api);
    const panel = await open(user, API_ISSUE_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    await user.click(within(panel).getByRole("button", { name: "Confirmar cierre" }));
    await waitFor(() => expect(within(panel).getByText("Registro actualizado")).toHaveFocus());
  });

  it("a failed transition moves the focus to the alert", async () => {
    const message = "No se puede cerrar un elemento en estado «Cerrado»: esa transición no está permitida.";
    const api = fakeApi({ transition: jest.fn().mockRejectedValue(new ApiError(409, "invalid_transition", message)) });
    const { user } = setup([API_ISSUE_OPEN], api);
    const panel = await open(user, API_ISSUE_OPEN);
    await user.click(within(panel).getByRole("button", { name: "Cerrar" }));
    await user.click(within(panel).getByRole("button", { name: "Confirmar cierre" }));
    await waitFor(() => expect(within(panel).getByRole("alert")).toHaveFocus());
  });

  it("proposing from an alert moves the focus to the detail of the proposal", async () => {
    const proposed = risk({ id: "RSK-FLOOD", status: "proposed", description: ALERTS[1].message, owner_id: null, origin_alert: "flood_zone" });
    const api = fakeApi({ proposeFromAlert: jest.fn().mockResolvedValue(proposed) });
    const { user } = setup([], api);
    const item = within(screen.getByRole("list", { name: ALERTS_LIST }))
      .getAllByRole("listitem")
      .find((li) => li.textContent?.includes(ALERTS[1].message))!;
    await user.click(within(item).getByRole("button", { name: "Proponer riesgo" }));
    await waitFor(() => expect(detail()).toHaveFocus());
  });

  it("the second click of a double click on «Registrar» does not send the emptied form again", async () => {
    const { user, api } = setup([]);
    const form = createForm();
    await user.type(within(form).getByLabelText("Descripción"), "Riesgo (ejemplo)");
    await user.selectOptions(within(form).getByLabelText("Propietario"), "arquitecta@ejemplo.example");
    const submit = within(form).getByRole("button", { name: "Registrar" });
    await user.click(submit);
    expect(await within(form).findByText("Registro creado")).toBeInTheDocument();
    fireEvent.click(submit, { detail: 2 });
    expect(within(form).getByText("Registro creado")).toBeInTheDocument();
    expect(within(form).queryByText("La descripción es obligatoria.")).not.toBeInTheDocument();
    expect(api.create).toHaveBeenCalledTimes(1);
  });

  it("the second click of a double click on «Guardar cambios» keeps «Cambios guardados»", async () => {
    const edited = risk({ impact: "low", version: 2 });
    const api = fakeApi({ edit: jest.fn().mockResolvedValue(edited) });
    const { user } = setup([API_RISK_OPEN], api);
    const panel = await open(user, API_RISK_OPEN);
    const form = within(panel).getByRole("form", { name: EDIT_FORM });
    await user.selectOptions(within(form).getByLabelText("Impacto"), "Bajo");
    const submit = within(form).getByRole("button", { name: "Guardar cambios" });
    await user.click(submit);
    expect(await within(panel).findByText("Cambios guardados")).toBeInTheDocument();
    fireEvent.click(submit, { detail: 2 });
    expect(within(panel).getByText("Cambios guardados")).toBeInTheDocument();
    expect(within(panel).queryByText("No hay cambios que guardar")).not.toBeInTheDocument();
  });
});

describe("long texts and narrow windows", () => {
  // jsdom has no layout: these pin the classes that keep a long text from widening the page (RGB-36 tester finding).
  it("a long description without spaces wraps and the table scrolls inside its panel", async () => {
    const long = risk({ description: "Descripción".repeat(40) });
    const { user } = setup([long]);
    expect(within(table()).getByRole("button", { name: long.description })).toHaveClass("wrap-anywhere", "min-w-48");
    expect(table().parentElement).toHaveClass("overflow-x-auto");
    const panel = await open(user, long);
    expect(within(panel).getByRole("heading", { level: 2 })).toHaveClass("wrap-anywhere");
  });
});

describe("accessibility", () => {
  it("no violations with the register, the alerts, an open detail and the dismissal reason", async () => {
    const { user, container } = setup([API_RISK_OPEN, API_RISK_PROPOSED, API_ISSUE_OPEN, API_RISK_DISMISSED]);
    expect(await axe(container)).toHaveNoViolations();
    const panel = await open(user, API_RISK_PROPOSED);
    await user.click(within(panel).getByRole("button", { name: "Descartar" }));
    expect(await axe(container)).toHaveNoViolations();
  });
});
