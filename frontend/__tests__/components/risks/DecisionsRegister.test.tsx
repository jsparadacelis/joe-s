/**
 * RGB-39 contract of the decisions register inside `@/components/risks/RisksScreen` (suggested component:
 * `@/components/risks/DecisionsRegister`). Same props as in RisksScreen.test.tsx:
 *   <RisksScreen code risks decisions members alerts today? api? />
 *
 *   - Table «Decisiones del proyecto» (inside an overflow-x-auto wrapper), insert only: what (summary, wrap-anywhere),
 *     who, when (dd/mm/aaaa), status «Vigente» / «Sustituida» and the chain: «Sustituye a «<summary>»» and
 *     «Sustituida por «<summary>»». The text «Las decisiones no se editan ni se borran: …» explains it. No edit or
 *     delete control exists. Empty: «Aún no hay decisiones registradas.»
 *   - One «Sustituir» button per row, enabled only with permissions.can_supersede; otherwise disabled with
 *     supersedeReason(decision) as visible text and accessible description.
 *   - Form «Nueva decisión»: textarea «Qué se decidió», input «Quién decidió», date «Fecha de la decisión» (today by
 *     default); submit «Registrar decisión»; notice «Decisión registrada». Sends {summary, decided_by, decided_on}
 *     trimmed, with no `supersedes` key.
 *   - «Sustituir» turns it into form «Sustituir decisión», shows «Sustituye a «<summary>»», moves the focus to «Qué se
 *     decidió», sends `supersedes: <id>` and has «Cancelar sustitución». After it the register shows the old decision
 *     as «Sustituida» (from the answer or from api.listDecisions) and the form is «Nueva decisión» again.
 *   - Errors: 422 with a field next to it; 403/409 in a role="alert" notice. A pending record is not sent twice.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { RisksScreen } from "@/components/risks/RisksScreen";
import { ApiError } from "@/lib/api";
import type { Decision, RisksApi } from "@/lib/risks";
import {
  ALERTS,
  API_DECISION_ALONE,
  API_DECISION_FIRST,
  API_DECISION_SECOND,
  API_DECISION_THIRD,
  MEMBERS,
  decision,
} from "../../helpers/risk-fixtures";

const CODE = "PRY-2026-001";
const TODAY = "2026-12-16";
const TABLE = "Decisiones del proyecto";
const NEW_FORM = "Nueva decisión";
const SUPERSEDE_FORM = "Sustituir decisión";
const CHAIN = [API_DECISION_FIRST, API_DECISION_SECOND, API_DECISION_THIRD, API_DECISION_ALONE];

function fakeApi(overrides: Partial<{ [K in keyof RisksApi]: jest.Mock }> = {}) {
  return {
    list: jest.fn().mockResolvedValue([]),
    create: jest.fn(),
    proposeFromAlert: jest.fn(),
    edit: jest.fn(),
    transition: jest.fn(),
    listDecisions: jest.fn().mockResolvedValue(CHAIN),
    recordDecision: jest.fn().mockResolvedValue(API_DECISION_ALONE),
    members: jest.fn().mockResolvedValue(MEMBERS),
    alerts: jest.fn().mockResolvedValue(ALERTS),
    ...overrides,
  };
}

function setup(decisions: Decision[], api = fakeApi()) {
  const user = userEvent.setup();
  const view = render(
    <RisksScreen
      code={CODE}
      risks={[]}
      decisions={decisions}
      members={MEMBERS}
      alerts={ALERTS}
      today={TODAY}
      api={api as unknown as RisksApi}
    />,
  );
  return { user, api, ...view };
}

const table = () => screen.getByRole("table", { name: TABLE });
function row(summary: string): HTMLElement {
  const found = within(table())
    .getAllByRole("row")
    .find((r) => within(r).queryAllByRole("cell").some((cell) => cell.textContent?.trim().startsWith(summary)));
  if (!found) throw new Error(`no row for ${summary}`);
  return found;
}
const supersede = (summary: string) => within(row(summary)).getByRole("button", { name: "Sustituir" });

describe("decisions register", () => {
  it("shows what, who, when and status of each decision, with the chain of substitutions", () => {
    setup(CHAIN);
    const third = row(API_DECISION_THIRD.summary);
    for (const text of ["Dirección del estudio (ejemplo)", "01/12/2026", "Vigente"]) expect(third).toHaveTextContent(text);
    expect(third).toHaveTextContent(`Sustituye a «${API_DECISION_SECOND.summary}»`);
    const second = row(API_DECISION_SECOND.summary);
    expect(second).toHaveTextContent("Sustituida");
    expect(second).toHaveTextContent(`Sustituye a «${API_DECISION_FIRST.summary}»`);
    expect(second).toHaveTextContent(`Sustituida por «${API_DECISION_THIRD.summary}»`);
    const first = row(API_DECISION_FIRST.summary);
    expect(first).toHaveTextContent(`Sustituida por «${API_DECISION_SECOND.summary}»`);
    expect(first).not.toHaveTextContent("Sustituye a");
    const alone = row(API_DECISION_ALONE.summary);
    for (const text of ["Cliente (ejemplo)", "10/10/2026", "Vigente"]) expect(alone).toHaveTextContent(text);
    expect(alone).not.toHaveTextContent("Sustituida");
    expect(alone).not.toHaveTextContent("Sustituye a");
  });

  it("is insert only: no edit or delete controls, and it says so", () => {
    setup(CHAIN);
    expect(screen.getByText(/Las decisiones no se editan ni se borran/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /editar|borrar|eliminar/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: /editar decisión/i })).not.toBeInTheDocument();
    for (const d of CHAIN) expect(screen.queryByDisplayValue(d.summary)).not.toBeInTheDocument();
  });

  it("an empty register says so", () => {
    setup([]);
    expect(screen.getByText("Aún no hay decisiones registradas.")).toBeInTheDocument();
  });

  it("«Sustituir» follows the server: superseded ones and read-only people get it disabled with the reason", () => {
    const readOnly = decision({ id: "DEC-RO", summary: "Decisión de solo lectura (ejemplo)", permissions: { can_supersede: false } });
    setup([...CHAIN, readOnly]);
    expect(supersede(API_DECISION_THIRD.summary)).toBeEnabled();
    expect(supersede(API_DECISION_ALONE.summary)).toBeEnabled();
    for (const summary of [API_DECISION_FIRST.summary, API_DECISION_SECOND.summary]) {
      expect(supersede(summary)).toBeDisabled();
      expect(supersede(summary)).toHaveAccessibleDescription("Ya fue sustituida: sustituye la más reciente de la cadena.");
    }
    expect(supersede(readOnly.summary)).toBeDisabled();
    expect(supersede(readOnly.summary)).toHaveAccessibleDescription("Solo el equipo que edita el proyecto puede sustituir decisiones.");
    expect(within(row(readOnly.summary)).getByText("Solo el equipo que edita el proyecto puede sustituir decisiones.")).toBeVisible();
  });
});

describe("recording a decision", () => {
  it("validates what, who and when (not in the future) before calling the API", async () => {
    const { user, api } = setup([]);
    const form = screen.getByRole("form", { name: NEW_FORM });
    expect(within(form).getByLabelText("Fecha de la decisión")).toHaveValue(TODAY);
    fireEvent.change(within(form).getByLabelText("Fecha de la decisión"), { target: { value: "2026-12-17" } });
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    expect(within(form).getByText("Indica qué se decidió.")).toBeInTheDocument();
    expect(within(form).getByText("Indica quién tomó la decisión.")).toBeInTheDocument();
    expect(within(form).getByText("La fecha de la decisión no puede ser futura.")).toBeInTheDocument();
    expect(within(form).getByLabelText("Qué se decidió")).toHaveAttribute("aria-invalid", "true");
    expect(api.recordDecision).not.toHaveBeenCalled();
  });

  it("records the trimmed decision without `supersedes` and adds it in force", async () => {
    const recorded = decision({ id: "DEC-NEW", summary: "Cubierta plana (ejemplo)", decided_by: "Cliente (ejemplo)", decided_on: "2026-12-10" });
    const api = fakeApi({ recordDecision: jest.fn().mockResolvedValue(recorded), listDecisions: jest.fn().mockResolvedValue([recorded]) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: NEW_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "  Cubierta plana (ejemplo)  ");
    await user.type(within(form).getByLabelText("Quién decidió"), " Cliente (ejemplo) ");
    fireEvent.change(within(form).getByLabelText("Fecha de la decisión"), { target: { value: "2026-12-10" } });
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    await waitFor(() =>
      expect(api.recordDecision).toHaveBeenCalledWith(CODE, {
        summary: "Cubierta plana (ejemplo)",
        decided_by: "Cliente (ejemplo)",
        decided_on: "2026-12-10",
      }),
    );
    expect(await screen.findByText("Decisión registrada")).toBeInTheDocument();
    expect(row("Cubierta plana (ejemplo)")).toHaveTextContent("Vigente");
  });

  it("a 422 with a field from the server is shown next to that field", async () => {
    const message = "El campo «Fecha de la decisión» no es válido: no puede ser una fecha futura.";
    const api = fakeApi({ recordDecision: jest.fn().mockRejectedValue(new ApiError(422, "invalid_field", message, "decided_on")) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: NEW_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "Cubierta plana (ejemplo)");
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    const date = within(form).getByLabelText("Fecha de la decisión");
    await waitFor(() => expect(date).toHaveAttribute("aria-invalid", "true"));
    expect(date).toHaveAccessibleDescription(expect.stringContaining(message));
  });

  it("a 403 is an alert with the server's message", async () => {
    const message = "No tienes permiso para modificar los riesgos ni las decisiones de este proyecto. Pueden hacerlo: Gerencia.";
    const api = fakeApi({ recordDecision: jest.fn().mockRejectedValue(new ApiError(403, "forbidden", message)) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: NEW_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "Cubierta plana (ejemplo)");
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
  });

  it("a pending record is not sent twice", async () => {
    const api = fakeApi({ recordDecision: jest.fn(() => new Promise(() => {})) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: NEW_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "Cubierta plana (ejemplo)");
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    const submit = within(form).getByRole("button", { name: "Registrar decisión" });
    await user.click(submit);
    fireEvent.click(submit);
    fireEvent.submit(form);
    expect(api.recordDecision).toHaveBeenCalledTimes(1);
  });
});

describe("superseding a decision", () => {
  it("records a new decision that supersedes the chosen one and shows the chain", async () => {
    const newest = decision({ id: "DEC-EJ-005", summary: "Fachada de piedra sin zócalo (ejemplo)", decided_on: TODAY, supersedes: API_DECISION_THIRD.id });
    const thirdSuperseded = { ...API_DECISION_THIRD, superseded_by: newest.id, permissions: { can_supersede: false } };
    const api = fakeApi({
      recordDecision: jest.fn().mockResolvedValue(newest),
      listDecisions: jest.fn().mockResolvedValue([API_DECISION_FIRST, API_DECISION_SECOND, thirdSuperseded, API_DECISION_ALONE, newest]),
    });
    const { user } = setup(CHAIN, api);
    await user.click(supersede(API_DECISION_THIRD.summary));
    const form = screen.getByRole("form", { name: SUPERSEDE_FORM });
    expect(form).toHaveTextContent(`Sustituye a «${API_DECISION_THIRD.summary}»`);
    expect(within(form).getByLabelText("Qué se decidió")).toHaveFocus();
    await user.type(within(form).getByLabelText("Qué se decidió"), newest.summary);
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    await waitFor(() =>
      expect(api.recordDecision).toHaveBeenCalledWith(CODE, {
        summary: newest.summary,
        decided_by: "Cliente (ejemplo)",
        decided_on: TODAY,
        supersedes: API_DECISION_THIRD.id,
      }),
    );
    await waitFor(() => expect(row(API_DECISION_THIRD.summary)).toHaveTextContent(`Sustituida por «${newest.summary}»`));
    expect(row(newest.summary)).toHaveTextContent(`Sustituye a «${API_DECISION_THIRD.summary}»`);
    expect(supersede(API_DECISION_THIRD.summary)).toBeDisabled();
    expect(screen.getByRole("form", { name: NEW_FORM })).toBeInTheDocument();
  });

  it("«Cancelar sustitución» goes back to a new decision without calling the API", async () => {
    const { user, api } = setup(CHAIN);
    await user.click(supersede(API_DECISION_ALONE.summary));
    const form = screen.getByRole("form", { name: SUPERSEDE_FORM });
    await user.click(within(form).getByRole("button", { name: "Cancelar sustitución" }));
    expect(screen.queryByRole("form", { name: SUPERSEDE_FORM })).not.toBeInTheDocument();
    expect(screen.getByRole("form", { name: NEW_FORM })).not.toHaveTextContent("Sustituye a");
    expect(api.recordDecision).not.toHaveBeenCalled();
  });

  it("a 409 decision_already_superseded is an alert with the server's message", async () => {
    const message = "Esa decisión ya fue sustituida por otra: sustituye la más reciente en su lugar.";
    const api = fakeApi({ recordDecision: jest.fn().mockRejectedValue(new ApiError(409, "decision_already_superseded", message)) });
    const { user } = setup(CHAIN, api);
    await user.click(supersede(API_DECISION_ALONE.summary));
    const form = screen.getByRole("form", { name: SUPERSEDE_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "Otra (ejemplo)");
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(message);
  });

  // Tester (build): cancelling dropped the focus to <body>; a repeated click re-sent the blank form.
  it("«Cancelar sustitución» brings the focus back to the «Sustituir» of that decision", async () => {
    const { user } = setup(CHAIN);
    await user.click(supersede(API_DECISION_ALONE.summary));
    await user.click(screen.getByRole("button", { name: "Cancelar sustitución" }));
    expect(supersede(API_DECISION_ALONE.summary)).toHaveFocus();
  });

  it("the second click of a double click on «Registrar decisión» does not send the blank form", async () => {
    const recorded = decision({ id: "DEC-NEW", summary: "Cubierta plana (ejemplo)" });
    const api = fakeApi({ recordDecision: jest.fn().mockResolvedValue(recorded) });
    const { user } = setup([], api);
    const form = screen.getByRole("form", { name: NEW_FORM });
    await user.type(within(form).getByLabelText("Qué se decidió"), "Cubierta plana (ejemplo)");
    await user.type(within(form).getByLabelText("Quién decidió"), "Cliente (ejemplo)");
    await user.click(within(form).getByRole("button", { name: "Registrar decisión" }));
    expect(await screen.findByText("Decisión registrada")).toBeInTheDocument();
    const fresh = screen.getByRole("form", { name: NEW_FORM });
    fireEvent.click(within(fresh).getByRole("button", { name: "Registrar decisión" }), { detail: 2 });
    expect(within(fresh).queryByText("Indica qué se decidió.")).not.toBeInTheDocument();
    expect(within(fresh).queryByRole("textbox", { name: "Qué se decidió" })).not.toHaveAttribute("aria-invalid");
    expect(api.recordDecision).toHaveBeenCalledTimes(1);
  });

  it("the second click of a double click on «Sustituir» does nothing", () => {
    setup(CHAIN);
    fireEvent.click(supersede(API_DECISION_ALONE.summary), { detail: 2 });
    expect(screen.queryByRole("form", { name: SUPERSEDE_FORM })).not.toBeInTheDocument();
  });
});

describe("long texts and accessibility", () => {
  it("a long summary without spaces wraps and the table scrolls inside its panel", () => {
    const long = decision({ id: "DEC-LONG", summary: "Decisión".repeat(60) });
    setup([long]);
    expect(within(table()).getByText(long.summary)).toHaveClass("wrap-anywhere");
    expect(table().parentElement).toHaveClass("overflow-x-auto");
  });

  // Tester (build, 320 px): «Quién» had no minimum width and «Cliente (ejemplo)» broke one letter per line; with a
  // minimum width the table scrolls inside its panel instead. jsdom does not measure, so the class is what is fixed.
  it("«Quién» keeps a minimum width so a narrow window scrolls the table instead of breaking every letter", () => {
    setup([API_DECISION_ALONE]);
    expect(within(table()).getByText(API_DECISION_ALONE.decided_by)).toHaveClass("wrap-anywhere", "min-w-32");
  });

  it("no violations with the chain and the supersede form open", async () => {
    const { user, container } = setup(CHAIN);
    expect(await axe(container)).toHaveNoViolations();
    await user.click(supersede(API_DECISION_THIRD.summary));
    expect(await axe(container)).toHaveNoViolations();
  });
});
