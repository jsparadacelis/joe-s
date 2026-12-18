/**
 * RGB-49 (review fixes) · `app/projects/[code]/team/page.tsx` with a sample project (`PRY-EJ-00N`, isSampleProject):
 *   the samples only live in the front end, so the page shows the notice
 *   «Proyecto de ejemplo: el equipo solo se gestiona en proyectos reales.», does NOT mount ProjectTeamEditor
 *   and never asks the API for the team (`/members`). Same pattern as the scoring page.
 *   A real project still mounts the editor.
 */
import { render, screen } from "@testing-library/react";
import TeamPage from "@/app/projects/[code]/team/page";
import { ProjectTeamEditor } from "@/components/project/ProjectTeamEditor";

jest.mock("next/navigation", () => ({
  usePathname: () => "/projects/PRY-EJ-001/team",
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));
jest.mock("@/components/project/ProjectTeamEditor", () => ({
  ProjectTeamEditor: jest.fn(({ code }: { code: string }) => <div data-testid="team-editor">{code}</div>),
}));

const SAMPLE_NOTICE = "Proyecto de ejemplo: el equipo solo se gestiona en proyectos reales.";
const reply = (status: number, body: unknown) => ({ ok: status < 300, status, text: async () => JSON.stringify(body) });
const page = (code: string) => TeamPage({ params: Promise.resolve({ code }) });

let original: typeof fetch;
let fetchMock: jest.Mock;
beforeEach(() => {
  original = globalThis.fetch;
  fetchMock = jest.fn(async () => reply(200, { code: "PRY-2026-001", name: "Test house", current_phase: 2 }));
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  (ProjectTeamEditor as unknown as jest.Mock).mockClear();
});
afterEach(() => {
  globalThis.fetch = original;
});

const requestedUrls = () => fetchMock.mock.calls.map((call) => String(call[0]));

describe("/projects/[code]/team with a sample project", () => {
  it("shows the sample project's name and code", async () => {
    render(await page("PRY-EJ-001"));
    expect(screen.getByRole("heading", { level: 1, name: "Vivienda unifamiliar (ejemplo)" })).toBeInTheDocument();
    expect(screen.getByText("PRY-EJ-001 · Equipo")).toBeInTheDocument();
  });

  it("explains that the team is only managed in real projects", async () => {
    render(await page("PRY-EJ-001"));
    expect(screen.getByText(SAMPLE_NOTICE)).toBeInTheDocument();
  });

  it("does not mount the team editor", async () => {
    render(await page("PRY-EJ-001"));
    expect(screen.queryByTestId("team-editor")).not.toBeInTheDocument();
    expect(ProjectTeamEditor).not.toHaveBeenCalled();
  });

  it("does not ask the API for the team", async () => {
    render(await page("PRY-EJ-001"));
    expect(requestedUrls().filter((url) => url.includes("/members"))).toEqual([]);
  });
});

describe("/projects/[code]/team with a real project", () => {
  it("still mounts the team editor and shows no sample notice", async () => {
    render(await page("PRY-2026-001"));
    expect(screen.getByTestId("team-editor")).toHaveTextContent("PRY-2026-001");
    expect(screen.queryByText(SAMPLE_NOTICE)).not.toBeInTheDocument();
  });
});
