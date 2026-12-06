/**
 * Contract of `@/components/project/HoldControl` (RGB-9):
 *   <HoldControl code disabled? onHeld? onOpenChange? />
 *   - Renders the «Retener» button.
 *   - Clicking it opens the «Confirmar retención» group with the «Motivo» field.
 *   - Without a reason it shows «El campo «Motivo» es obligatorio.» and does not call holdProject.
 *   - With a reason it calls holdProject(code, reason), refreshes and calls onHeld.
 *   - An API error is shown in its own alert (not shared with the promote one).
 */

const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

jest.mock("@/lib/start", () => ({
  holdProject: jest.fn(),
}));

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { ApiError } from "@/lib/api";
import { holdProject } from "@/lib/start";
import { HoldControl } from "@/components/project/HoldControl";

const CODE = "PRY-2026-001";
const HOLD_RESULT = {
  ok: true,
  action: "hold" as const,
  previousPhase: 2,
  currentPhase: 2,
  frozenVersion: null as number | null,
};

const mockHoldProject = holdProject as jest.Mock;

function setup(extraProps: Record<string, unknown> = {}) {
  const user = userEvent.setup();
  const { container } = render(<HoldControl code={CODE} {...extraProps} />);
  return { user, container };
}

const holdButton = () => screen.getByRole("button", { name: "Retener" });
const reasonField = () => screen.getByRole("textbox", { name: "Motivo" });

beforeEach(() => {
  mockRefresh.mockClear();
  mockHoldProject.mockClear();
  mockHoldProject.mockResolvedValue(HOLD_RESULT);
});

describe("<HoldControl>", () => {
  it("renders the Hold button", () => {
    setup();
    expect(holdButton()).toBeInTheDocument();
  });

  it("is disabled when the disabled prop is set", () => {
    setup({ disabled: true });
    expect(holdButton()).toBeDisabled();
  });

  it("requires a reason before retaining and does not call holdProject", async () => {
    const { user } = setup();
    await user.click(holdButton());
    expect(reasonField()).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Confirmar retención" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("El campo «Motivo» es obligatorio.")
    );
    expect(mockHoldProject).not.toHaveBeenCalled();
  });

  it("retains the project, refreshes and calls onHeld", async () => {
    const onHeld = jest.fn();
    const { user } = setup({ onHeld });
    await user.click(holdButton());
    await user.clear(reasonField());
    await user.type(reasonField(), "Waiting for the survey");
    await user.click(screen.getByRole("button", { name: "Confirmar retención" }));
    await waitFor(() => expect(mockHoldProject).toHaveBeenCalledWith(CODE, "Waiting for the survey"));
    expect(mockRefresh).toHaveBeenCalled();
    expect(onHeld).toHaveBeenCalledWith("Waiting for the survey");
    expect(await screen.findByRole("status")).toHaveTextContent("Proyecto retenido.");
  });

  it("shows an API error in its own alert without calling onHeld", async () => {
    const onHeld = jest.fn();
    mockHoldProject.mockRejectedValue(
      new ApiError(403, "no_authority", "No tienes autoridad para esta acción en la fase 2.")
    );
    const { user } = setup({ onHeld });
    await user.click(holdButton());
    await user.clear(reasonField());
    await user.type(reasonField(), "reason");
    await user.click(screen.getByRole("button", { name: "Confirmar retención" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "No tienes autoridad para esta acción en la fase 2."
      )
    );
    expect(onHeld).not.toHaveBeenCalled();
  });

  it("has no axe violations: idle, opening and after retaining", async () => {
    const { container, user } = setup();
    expect(await axe(container)).toHaveNoViolations();

    await user.click(holdButton());
    expect(await axe(container)).toHaveNoViolations();

    await user.clear(reasonField());
    await user.type(reasonField(), "reason");
    await user.click(screen.getByRole("button", { name: "Confirmar retención" }));
    await waitFor(() => expect(screen.getByRole("status")).toBeInTheDocument());
    expect(await axe(container)).toHaveNoViolations();
  });
});
