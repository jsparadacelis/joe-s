/**
 * ProjectTabs (`@/components/project/ProjectTabs`): after «Entregables» (RGB-36) come «Cambios» (RGB-38,
 * `/projects/{code}/change-requests`), «Riesgos» (RGB-39, `/projects/{code}/risks`) and «Trámite municipal» (RGB-37,
 * `/projects/{code}/municipal`, after «Riesgos»), each active
 * (aria-current="page") only on its route; «Tareas y semana» (RGB-40, `/projects/{code}/tasks`) comes after
 * «Plan y tiempos»; the <nav> gets `overflow-x-auto` so the tabs never widen the page.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { ProjectTabs } from "@/components/project/ProjectTabs";

const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({ usePathname: () => mockPathname() }));

function nav() {
  return screen.getByRole("navigation", { name: "Secciones del proyecto" });
}
const PHASE = "Fase y promoción";
const PLAN = "Plan y tiempos";
const TASKS = "Tareas y semana";
const TEAM = "Equipo";
const DELIVERABLES = "Entregables";
const CHANGES = "Cambios";
const RISKS = "Riesgos";
const MUNICIPAL = "Trámite municipal";

describe("ProjectTabs", () => {
  beforeEach(() => mockPathname.mockReturnValue("/projects/PRY-EJ-001/phase/3"));

  it("is a «Secciones del proyecto» navigation whose links have the exact text, «Riesgos» then «Trámite municipal» last", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    const links = within(nav()).getAllByRole("link");
    expect(links.map((l) => l.textContent?.trim())).toEqual([
      PHASE,
      PLAN,
      TASKS,
      TEAM,
      DELIVERABLES,
      CHANGES,
      RISKS,
      MUNICIPAL,
    ]);
  });

  it("«Tareas y semana» (RGB-40) leads to the task board after «Plan y tiempos»", () => {
    render(<ProjectTabs code="PRY-EJ-003" currentPhase={6} />);
    expect(screen.getByRole("link", { name: TASKS })).toHaveAttribute("href", "/projects/PRY-EJ-003/tasks");
  });

  it("in the tasks route only «Tareas y semana» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/tasks");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    for (const link of within(nav()).getAllByRole("link")) {
      if (link.textContent?.trim() === TASKS) expect(link).toHaveAttribute("aria-current", "page");
      else expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("«Tareas y semana» is not active in the other routes", () => {
    for (const path of [
      "/projects/PRY-EJ-001/phase/3",
      "/projects/PRY-EJ-001/plan-and-timing",
      "/projects/PRY-EJ-001/tasks-old",
      "/projects/PRY-EJ-001/team",
    ]) {
      mockPathname.mockReturnValue(path);
      const { unmount } = render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
      expect(screen.getByRole("link", { name: TASKS })).not.toHaveAttribute("aria-current");
      unmount();
    }
  });

  it("«Trámite municipal» (RGB-37) leads to the municipal procedure of the project", () => {
    render(<ProjectTabs code="PRY-EJ-006" currentPhase={4} />);
    expect(screen.getByRole("link", { name: MUNICIPAL })).toHaveAttribute("href", "/projects/PRY-EJ-006/municipal");
  });

  it("in the municipal route only «Trámite municipal» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-006/municipal");
    render(<ProjectTabs code="PRY-EJ-006" currentPhase={4} />);
    for (const link of within(nav()).getAllByRole("link")) {
      if (link.textContent?.trim() === MUNICIPAL) expect(link).toHaveAttribute("aria-current", "page");
      else expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("«Trámite municipal» is not active in the other routes", () => {
    for (const path of ["/projects/PRY-EJ-006/risks", "/projects/PRY-EJ-006/deliverables", "/projects/PRY-EJ-006/municipal-old"]) {
      mockPathname.mockReturnValue(path);
      const { unmount } = render(<ProjectTabs code="PRY-EJ-006" currentPhase={4} />);
      expect(screen.getByRole("link", { name: MUNICIPAL })).not.toHaveAttribute("aria-current");
      unmount();
    }
  });

  it("«Riesgos» (RGB-39) leads to the risks tab of the project", () => {
    render(<ProjectTabs code="PRY-EJ-003" currentPhase={6} />);
    expect(screen.getByRole("link", { name: RISKS })).toHaveAttribute("href", "/projects/PRY-EJ-003/risks");
  });

  it("in the risks route only «Riesgos» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/risks");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: RISKS })).toHaveAttribute("aria-current", "page");
    for (const link of within(nav()).getAllByRole("link")) {
      if (link.textContent?.trim() === RISKS) expect(link).toHaveAttribute("aria-current", "page");
      else expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("«Riesgos» is not active in the other routes", () => {
    for (const path of [
      "/projects/PRY-EJ-001/phase/3",
      "/projects/PRY-EJ-001/team",
      "/projects/PRY-EJ-001/deliverables",
      "/projects/PRY-EJ-001/risks-old",
    ]) {
      mockPathname.mockReturnValue(path);
      const { unmount } = render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
      expect(screen.getByRole("link", { name: RISKS })).not.toHaveAttribute("aria-current");
      unmount();
    }
  });

  it("«Fase y promoción» leads to the current phase and «Plan y tiempos» to its tab", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: PHASE })).toHaveAttribute("href", "/projects/PRY-EJ-001/phase/3");
    expect(screen.getByRole("link", { name: PLAN })).toHaveAttribute("href", "/projects/PRY-EJ-001/plan-and-timing");
  });

  it("«Equipo» (RGB-49) leads to the team tab of the project", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: TEAM })).toHaveAttribute("href", "/projects/PRY-EJ-001/team");
  });

  it("«Entregables» (RGB-36) leads to the deliverables tab of the project", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: DELIVERABLES })).toHaveAttribute("href", "/projects/PRY-EJ-001/deliverables");
  });

  it("«Cambios» (RGB-38) leads to the change register of the project", () => {
    render(<ProjectTabs code="PRY-EJ-003" currentPhase={6} />);
    expect(screen.getByRole("link", { name: CHANGES })).toHaveAttribute("href", "/projects/PRY-EJ-003/change-requests");
  });

  it("in the change-requests route only «Cambios» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/change-requests");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: CHANGES })).toHaveAttribute("aria-current", "page");
    for (const other of [PHASE, PLAN, TEAM, DELIVERABLES]) {
      expect(screen.getByRole("link", { name: other })).not.toHaveAttribute("aria-current");
    }
  });

  it("«Cambios» is not active in the other routes", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/team");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: CHANGES })).not.toHaveAttribute("aria-current");
  });

  it("in the team route only «Equipo» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/team");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: TEAM })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: PHASE })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: PLAN })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: DELIVERABLES })).not.toHaveAttribute("aria-current");
  });

  it("in the deliverables route only «Entregables» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/deliverables");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: DELIVERABLES })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: PHASE })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: PLAN })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: TEAM })).not.toHaveAttribute("aria-current");
  });

  it("«Equipo» and «Entregables» are not active in the other routes", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: TEAM })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: DELIVERABLES })).not.toHaveAttribute("aria-current");
  });

  it("uses the received code and current phase", () => {
    render(<ProjectTabs code="PRY-EJ-003" currentPhase={6} />);
    expect(screen.getByRole("link", { name: PHASE })).toHaveAttribute("href", "/projects/PRY-EJ-003/phase/6");
    expect(screen.getByRole("link", { name: PLAN })).toHaveAttribute("href", "/projects/PRY-EJ-003/plan-and-timing");
  });

  it("current phase 0 links to /phase/0", () => {
    render(<ProjectTabs code="PRY-EJ-002" currentPhase={0} />);
    expect(screen.getByRole("link", { name: PHASE })).toHaveAttribute("href", "/projects/PRY-EJ-002/phase/0");
  });

  it.each(["/projects/PRY-EJ-001/phase/3", "/projects/PRY-EJ-001/phase/1", "/projects/PRY-EJ-001/phase/7"])(
    "in %s only «Fase y promoción» has aria-current=page",
    (path) => {
      mockPathname.mockReturnValue(path);
      render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
      expect(screen.getByRole("link", { name: PHASE })).toHaveAttribute("aria-current", "page");
      expect(screen.getByRole("link", { name: PLAN })).not.toHaveAttribute("aria-current");
    },
  );

  it("in plan-y-tiempos only «Plan y tiempos» has aria-current=page", () => {
    mockPathname.mockReturnValue("/projects/PRY-EJ-001/plan-and-timing");
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(screen.getByRole("link", { name: PLAN })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: PHASE })).not.toHaveAttribute("aria-current");
  });

  it.each(["/projects/PRY-EJ-001", "/portfolio", "/"])("on route %s no tab is active", (path) => {
    mockPathname.mockReturnValue(path);
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    for (const l of within(nav()).getAllByRole("link")) expect(l).not.toHaveAttribute("aria-current");
  });

  it("Tab goes through the tabs in order", async () => {
    const user = userEvent.setup();
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    await user.tab();
    expect(screen.getByRole("link", { name: PHASE })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: PLAN })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: TASKS })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: TEAM })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: DELIVERABLES })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: CHANGES })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: RISKS })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: MUNICIPAL })).toHaveFocus();
  });

  it("Enter on a focused tab activates its link", async () => {
    const user = userEvent.setup();
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    const target = screen.getByRole("link", { name: PLAN });
    const onClick = jest.fn((e: Event) => e.preventDefault());
    target.addEventListener("click", onClick);
    await user.tab();
    await user.tab();
    expect(target).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it.each([
    "/projects/PRY-EJ-001/phase/3",
    "/projects/PRY-EJ-001/plan-and-timing",
    "/projects/PRY-EJ-001/tasks",
    "/projects/PRY-EJ-001/team",
    "/projects/PRY-EJ-001/deliverables",
    "/projects/PRY-EJ-001/change-requests",
    "/projects/PRY-EJ-001/risks",
    "/projects/PRY-EJ-001/municipal",
  ])(
    "no accessibility violations in %s",
    async (path) => {
      mockPathname.mockReturnValue(path);
      const { container } = render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
      expect(await axe(container)).toHaveNoViolations();
    },
  );

  // With the fourth tab the row measured 389 px in the build (RGB-36) and widened every project page at 320 px.
  it("the tabs scroll sideways instead of widening the page on a narrow window", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(nav()).toHaveClass("overflow-x-auto");
  });
});
