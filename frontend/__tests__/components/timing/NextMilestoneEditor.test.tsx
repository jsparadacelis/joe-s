import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { NextMilestoneEditor } from "@/components/timing/NextMilestoneEditor";
import { ApiError } from "@/lib/api";
import type { NextMilestone } from "@/lib/next-milestone";

const CURRENT: NextMilestone = { name: "Design review (sample)", dueOn: "2026-12-10", canEdit: true };

function setup(initial: NextMilestone = CURRENT, saveAction?: jest.Mock) {
  const save = saveAction ?? jest.fn().mockImplementation(async (draft: { name: string; dueOn: string }) => ({ ...draft, canEdit: true }));
  const user = userEvent.setup();
  const view = render(<NextMilestoneEditor code="PRY-2026-001" initial={initial} saveAction={save} />);
  return { user, save, ...view };
}

const editButton = () => screen.getByRole("button", { name: "Editar próximo hito" });
const nameField = () => screen.getByLabelText("Nombre");
const dateField = () => screen.getByLabelText("Fecha");
const saveButton = () => screen.getByRole("button", { name: /Guardar|Guardando…/ });

describe("NextMilestoneEditor · idle", () => {
  it("shows the current milestone and its date (dd/mm/aaaa) with a «Próximo hito» heading", () => {
    setup();
    expect(screen.getByRole("heading", { name: "Próximo hito" })).toBeInTheDocument();
    expect(screen.getByText("Design review (sample)")).toBeInTheDocument();
    expect(screen.getByText("10/12/2026")).toBeInTheDocument();
    expect(editButton()).toBeEnabled();
    expect(screen.queryByLabelText("Nombre")).not.toBeInTheDocument();
  });

  it("says when there is no milestone yet", () => {
    setup({ name: null, dueOn: null, canEdit: true });
    expect(screen.getByText("Sin próximo hito")).toBeInTheDocument();
    expect(screen.getByText("Sin fecha")).toBeInTheDocument();
  });

  it("without permission the button is disabled and the reason is visible and linked", () => {
    setup({ ...CURRENT, canEdit: false });
    const button = editButton();
    expect(button).toBeDisabled();
    const reason = screen.getByText("Solo un socio, un director o el director de proyecto puede editar el próximo hito.");
    expect(button).toHaveAttribute("aria-describedby", reason.id);
  });

  it("has no accessibility violations", async () => {
    const { container } = setup();
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("NextMilestoneEditor · editing", () => {
  it("opens the form prefilled and moves the focus to «Nombre»", async () => {
    const { user } = setup();
    await user.click(editButton());
    expect(nameField()).toHaveValue("Design review (sample)");
    expect(dateField()).toHaveValue("2026-12-10");
    expect(nameField()).toHaveFocus();
  });

  it("«Cancelar» closes the form, keeps the milestone and returns the focus to the button", async () => {
    const { user, save } = setup();
    await user.click(editButton());
    await user.clear(nameField());
    await user.type(nameField(), "Other");
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByLabelText("Nombre")).not.toBeInTheDocument();
    expect(screen.getByText("Design review (sample)")).toBeInTheDocument();
    expect(editButton()).toHaveFocus();
    expect(save).not.toHaveBeenCalled();
  });

  it("shows field errors in Spanish as alerts, focuses the first one and does not save", async () => {
    const { user, save } = setup();
    await user.click(editButton());
    await user.clear(nameField());
    await user.clear(dateField());
    await user.click(saveButton());
    const alerts = screen.getAllByRole("alert");
    expect(alerts.map((a) => a.textContent)).toEqual(["El campo «Nombre» es obligatorio.", "El campo «Fecha» es obligatorio."]);
    expect(nameField()).toHaveAttribute("aria-invalid", "true");
    expect(nameField()).toHaveFocus();
    expect(save).not.toHaveBeenCalled();
  });

  it("has no accessibility violations with errors shown", async () => {
    const { user, container } = setup();
    await user.click(editButton());
    await user.clear(nameField());
    await user.click(saveButton());
    expect(await axe(container)).toHaveNoViolations();
  });

  it("saves the trimmed values, shows the new milestone, confirms and refocuses the button", async () => {
    const { user, save } = setup();
    await user.click(editButton());
    await user.clear(nameField());
    await user.type(nameField(), "  Basic design delivery (sample) ");
    await user.clear(dateField());
    await user.type(dateField(), "2027-01-15");
    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith({ name: "Basic design delivery (sample)", dueOn: "2027-01-15" });
    await waitFor(() => expect(screen.getByText("Basic design delivery (sample)")).toBeInTheDocument());
    expect(screen.getByText("15/01/2027")).toBeInTheDocument();
    expect(screen.getByText("Próximo hito guardado.")).toBeInTheDocument();
    expect(editButton()).toHaveFocus();
  });

  it("an API field error lands on its field", async () => {
    const save = jest.fn().mockRejectedValue(
      new ApiError(422, "invalid_field", "El campo «Fecha» no es válido: no es una fecha existente.", "due_on"),
    );
    const { user } = setup(CURRENT, save);
    await user.click(editButton());
    await user.click(saveButton());
    expect(await screen.findByText("El campo «Fecha» no es válido: no es una fecha existente.")).toHaveAttribute("role", "alert");
    expect(dateField()).toHaveFocus();
  });

  it("any other API error is shown as an alert and the form stays open", async () => {
    const save = jest.fn().mockRejectedValue(new ApiError(403, "no_authority", "No tienes autoridad para cambiar el próximo hito."));
    const { user } = setup(CURRENT, save);
    await user.click(editButton());
    await user.click(saveButton());
    const alert = await screen.findByText("No tienes autoridad para cambiar el próximo hito.");
    expect(alert).toHaveAttribute("role", "alert");
    expect(nameField()).toBeInTheDocument();
  });

  it("does not send twice while saving", async () => {
    let resolve: (value: NextMilestone) => void = () => undefined;
    const save = jest.fn().mockReturnValue(new Promise<NextMilestone>((r) => (resolve = r)));
    const { user } = setup(CURRENT, save);
    await user.click(editButton());
    await user.click(saveButton());
    expect(saveButton()).toBeDisabled();
    expect(save).toHaveBeenCalledTimes(1);
    resolve(CURRENT);
    await waitFor(() => expect(screen.queryByLabelText("Nombre")).not.toBeInTheDocument());
  });
});
