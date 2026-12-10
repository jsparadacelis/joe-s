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

describe("NextMilestoneEditor · overdue (RGB-11 B2)", () => {
  function setupToday(initial: NextMilestone, today?: string) {
    return render(<NextMilestoneEditor code="PRY-2026-001" initial={initial} today={today} saveAction={jest.fn()} />);
  }

  it("a past date shows «Vencido hace N días» next to the date, at rest", () => {
    setupToday({ ...CURRENT, dueOn: "2026-12-07" }, "2026-12-10");
    const text = screen.getByText("Vencido hace 3 días");
    expect(text).toHaveClass("text-bad");
    expect(text.closest("dd")).toHaveTextContent("07/12/2026");
  });

  it("uses the singular for one day", () => {
    setupToday({ ...CURRENT, dueOn: "2026-12-09" }, "2026-12-10");
    expect(screen.getByText("Vencido hace 1 día")).toBeInTheDocument();
  });

  it.each([
    ["today", "2026-12-10"],
    ["a future date", "2026-12-24"],
  ])("%s is not overdue", (_label, dueOn) => {
    setupToday({ ...CURRENT, dueOn }, "2026-12-10");
    expect(screen.queryByText(/Vencido hace/)).not.toBeInTheDocument();
  });

  it("without a date there is no overdue text", () => {
    setupToday({ name: "Sketch (sample)", dueOn: null, canEdit: true }, "2026-12-10");
    expect(screen.queryByText(/Vencido hace/)).not.toBeInTheDocument();
    expect(screen.getByText("Sin fecha")).toBeInTheDocument();
  });

  it("without the today prop it uses the local browser date (fake clock, deterministic)", () => {
    jest.useFakeTimers({ now: new Date(2026, 11, 10, 12, 0) });
    try {
      setupToday({ ...CURRENT, dueOn: "2026-12-08" });
      expect(screen.getByText("Vencido hace 2 días")).toBeInTheDocument();
    } finally {
      jest.useRealTimers();
    }
  });

  it("after saving a past date the text appears; after saving a future date it goes away", async () => {
    const user = userEvent.setup();
    const save = jest
      .fn()
      .mockImplementationOnce(async (draft: { name: string; dueOn: string }) => ({ ...draft, canEdit: true }))
      .mockImplementationOnce(async (draft: { name: string; dueOn: string }) => ({ ...draft, canEdit: true }));
    render(<NextMilestoneEditor code="PRY-2026-001" initial={CURRENT} today="2026-12-10" saveAction={save} />);
    expect(screen.queryByText(/Vencido hace/)).not.toBeInTheDocument();

    await user.click(editButton());
    await user.clear(dateField());
    await user.type(dateField(), "2026-12-01");
    await user.click(saveButton());
    expect(await screen.findByText("Vencido hace 9 días")).toBeInTheDocument();

    await user.click(editButton());
    await user.clear(dateField());
    await user.type(dateField(), "2026-12-30");
    await user.click(saveButton());
    await waitFor(() => expect(screen.queryByText(/Vencido hace/)).not.toBeInTheDocument());
  });

  it("no accessibility violations with an overdue milestone", async () => {
    const { container } = setupToday({ ...CURRENT, dueOn: "2026-12-01" }, "2026-12-10");
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("NextMilestoneEditor · server render (RGB-11 B2, judge)", () => {
  it("without the today prop the server markup has no overdue text (the server clock is not the browser's)", () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { renderToString } = require("react-dom/server") as typeof import("react-dom/server");
    jest.useFakeTimers({ now: new Date(2026, 11, 10, 12, 0) });
    try {
      const html = renderToString(
        <NextMilestoneEditor code="PRY-2026-001" initial={{ ...CURRENT, dueOn: "2026-12-01" }} saveAction={jest.fn()} />,
      );
      expect(html).toContain("01/12/2026");
      expect(html).not.toContain("Vencido hace");
    } finally {
      jest.useRealTimers();
    }
  });

  it("with the today prop the server markup already has the overdue text", () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { renderToString } = require("react-dom/server") as typeof import("react-dom/server");
    const html = renderToString(
      <NextMilestoneEditor code="PRY-2026-001" initial={{ ...CURRENT, dueOn: "2026-12-01" }} today="2026-12-10" saveAction={jest.fn()} />,
    );
    expect(html).toContain("Vencido hace 9 días");
  });
});
