/** RGB-44 · who sees the download buttons, and which file each one asks for. */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { SheetPdfDownload } from "@/components/export/SheetPdfDownload";
import { StudyExportPanel } from "@/components/export/StudyExportPanel";
import type { Me } from "@/lib/me";

const as = (role: string) => {
  const me: Me = { role, qualifications: [] };
  return () => Promise.resolve(me);
};
const never = () => new Promise<Me>(() => undefined);
const OTHER_ROLES = ["project_director", "technical_lead", "architect", "site_collaborator", "administration", "intern"];
const FILE = { blob: new Blob(["x"]), contentDisposition: null };

describe("<StudyExportPanel>", () => {
  it.each(["partner", "director"])("%s sees both buttons and the warning about emails", async (role) => {
    const { container } = render(<StudyExportPanel meFetcher={as(role)} />);
    expect(await screen.findByRole("region", { name: "Exportar datos del estudio" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Descargar JSON" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Descargar CSV (zip)" })).toBeEnabled();
    expect(screen.getByText(/correos del equipo/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each(OTHER_ROLES)("%s sees nothing", async (role) => {
    const { container } = render(<StudyExportPanel meFetcher={as(role)} />);
    await act(async () => undefined);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows nothing while the role loads or when it cannot be read", async () => {
    const loading = render(<StudyExportPanel meFetcher={never} />);
    expect(loading.container).toBeEmptyDOMElement();
    const failed = render(<StudyExportPanel meFetcher={() => Promise.reject(new Error("down"))} />);
    await act(async () => undefined);
    expect(failed.container).toBeEmptyDOMElement();
  });

  it("each button asks for its own file", async () => {
    const download = jest.fn().mockResolvedValue(FILE);
    const save = jest.fn();
    render(<StudyExportPanel meFetcher={as("partner")} download={download} save={save} />);
    await userEvent.click(await screen.findByRole("button", { name: "Descargar JSON" }));
    await userEvent.click(screen.getByRole("button", { name: "Descargar CSV (zip)" }));
    expect(download.mock.calls.map(([path]) => path)).toEqual(["/api/export/study.json", "/api/export/study.zip"]);
    expect(save.mock.calls.map(([, name]) => name)).toEqual(["rgb-study.json", "rgb-study.zip"]);
  });
});

describe("<SheetPdfDownload>", () => {
  it.each(["partner", "director"])("%s downloads the sheet of the project", async (role) => {
    const download = jest.fn().mockResolvedValue(FILE);
    const save = jest.fn();
    render(<SheetPdfDownload code="PRY-2026-001" meFetcher={as(role)} download={download} save={save} />);
    await userEvent.click(await screen.findByRole("button", { name: "Descargar PDF" }));
    expect(download.mock.calls[0][0]).toBe("/api/projects/PRY-2026-001/sheet.pdf");
    expect(save).toHaveBeenCalledWith(FILE.blob, "rgb-sheet-PRY-2026-001.pdf");
  });

  it("escapes the code in the path", async () => {
    const download = jest.fn().mockResolvedValue(FILE);
    render(<SheetPdfDownload code="a/b?c" meFetcher={as("partner")} download={download} save={jest.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Descargar PDF" }));
    expect(download.mock.calls[0][0]).toBe("/api/projects/a%2Fb%3Fc/sheet.pdf");
  });

  it.each(OTHER_ROLES)("%s sees nothing", async (role) => {
    const { container } = render(<SheetPdfDownload code="PRY-2026-001" meFetcher={as(role)} />);
    await act(async () => undefined);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows nothing when the role cannot be read", async () => {
    const { container } = render(<SheetPdfDownload code="PRY-2026-001" meFetcher={() => Promise.reject(new Error("down"))} />);
    await act(async () => undefined);
    expect(container).toBeEmptyDOMElement();
  });
});
