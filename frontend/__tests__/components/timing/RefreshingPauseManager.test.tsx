import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RefreshingPauseManager } from "@/components/timing/RefreshingPauseManager";
import type { ProjectPause } from "@/lib/pauses";

const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

const ACTIVE: ProjectPause = {
  id: "active-1",
  phase: 3,
  reason: "authority-wait",
  startedOn: "2026-11-30",
  expectedResumption: "2026-12-21",
  resumedOn: null,
  overdue: false,
  daysOverdue: 0,
};

beforeEach(() => mockRefresh.mockClear());

describe("RefreshingPauseManager (RGB-23 B)", () => {
  it("does not show the history of the pause manager (the timing history is the only one)", () => {
    render(<RefreshingPauseManager code="PRY-2026-005" initial={{ active: ACTIVE, history: [] }} />);
    expect(screen.getByRole("heading", { name: "Pausa activa" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("refreshes the page after resuming, so the summary and the history read the new clock", async () => {
    const user = userEvent.setup();
    render(
      <RefreshingPauseManager
        code="PRY-2026-005"
        initial={{ active: ACTIVE, history: [] }}
        resumeAction={jest.fn().mockResolvedValue({ ...ACTIVE, resumedOn: "2026-12-09" })}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Reanudar" }));
    await user.click(screen.getByRole("button", { name: "Confirmar reanudación" }));
    await screen.findByRole("button", { name: "Pausar proyecto" });
    expect(mockRefresh).toHaveBeenCalledTimes(1);
  });
});
