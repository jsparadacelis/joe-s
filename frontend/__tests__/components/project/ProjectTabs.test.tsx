/**
 * Contract of `@/components/project/ProjectTabs` (<ProjectTabs code currentPhase />): navigation «Secciones del
 * proyecto» with «Fase y promoción», «Plan y tiempos», «Equipo», «Entregables» (RGB-36) first and, since RGB-39, a
 * «Riesgos» link to `/projects/{code}/risks` after «Entregables» (aria-current="page" only on that route). The nav
 * scrolls sideways (overflow-x-auto).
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
const TEAM = "Equipo";
const DELIVERABLES = "Entregables";
const RISKS = "Riesgos";

describe("ProjectTabs", () => {
  beforeEach(() => mockPathname.mockReturnValue("/projects/PRY-EJ-001/phase/3"));

  // Other tasks add tabs in parallel («Cambios» will sit between «Entregables» and «Riesgos»): the first four keep
  // their order and «Riesgos» (RGB-39) comes after «Entregables», without fixing its exact position.
  it("is a «Secciones del proyecto» navigation that starts with the four base tabs and has «Riesgos» after «Entregables»", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    const texts = within(nav())
      .getAllByRole("link")
      .map((l) => l.textContent?.trim());
    expect(texts.slice(0, 4)).toEqual([PHASE, PLAN, TEAM, DELIVERABLES]);
    expect(texts.filter((t) => t === RISKS)).toHaveLength(1);
    expect(texts.indexOf(RISKS)).toBeGreaterThan(texts.indexOf(DELIVERABLES));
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

  it("Tab goes through the four base tabs in order", async () => {
    const user = userEvent.setup();
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    await user.tab();
    expect(screen.getByRole("link", { name: PHASE })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: PLAN })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: TEAM })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: DELIVERABLES })).toHaveFocus();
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
    "/projects/PRY-EJ-001/team",
    "/projects/PRY-EJ-001/deliverables",
    "/projects/PRY-EJ-001/risks",
  ])(
    "no accessibility violations in %s",
    async (path) => {
      mockPathname.mockReturnValue(path);
      const { container } = render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
      expect(await axe(container)).toHaveNoViolations();
    },
  );

  // With the fourth tab the row measured 389 px in the build and widened every project page at 320 px.
  it("the tabs scroll sideways instead of widening the page on a narrow window", () => {
    render(<ProjectTabs code="PRY-EJ-001" currentPhase={3} />);
    expect(nav()).toHaveClass("overflow-x-auto");
  });
});
