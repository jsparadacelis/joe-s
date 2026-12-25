/** RGB-44 · one download: busy state, errors with retry, no double request and nothing after leaving the screen. */
import { StrictMode } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { DownloadButton, type DownloadButtonProps } from "@/components/export/DownloadButton";
import { ApiError, type ApiDownload, type DownloadedFile } from "@/lib/api";

const FILE: DownloadedFile = { blob: new Blob(["{}"]), contentDisposition: 'attachment; filename="rgb-study-2026-12-24.json"' };

function deferred() {
  let resolve!: (file: DownloadedFile) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<DownloadedFile>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function setup(download: ApiDownload, extra: Partial<DownloadButtonProps> = {}) {
  const save = jest.fn();
  const view = render(
    <StrictMode>
      <DownloadButton label="Descargar JSON" file="el JSON" path="/api/export/study.json" fallbackName="rgb-study.json" download={download} save={save} {...extra} />
    </StrictMode>,
  );
  return { save, ...view };
}
const button = () => screen.getByRole("button");

describe("<DownloadButton>", () => {
  it("asks for its path and saves the file with the name of the server", async () => {
    const download = jest.fn().mockResolvedValue(FILE);
    const { save } = setup(download);
    await userEvent.click(button());
    expect(download).toHaveBeenCalledWith("/api/export/study.json", { signal: expect.any(AbortSignal) });
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith(FILE.blob, "rgb-study-2026-12-24.json");
    expect(screen.getByRole("status")).toHaveTextContent("Descarga lista: rgb-study-2026-12-24.json");
  });

  it("uses the default name without the header", async () => {
    const { save } = setup(jest.fn().mockResolvedValue({ ...FILE, contentDisposition: null }));
    await userEvent.click(button());
    expect(save).toHaveBeenCalledWith(FILE.blob, "rgb-study.json");
  });

  it("while it lasts: «Preparando…», disabled and announced; then it is back with the focus", async () => {
    const pending = deferred();
    setup(() => pending.promise);
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    await userEvent.click(button());
    expect(button()).toBeDisabled();
    expect(button()).toHaveTextContent("Preparando…");
    expect(screen.getByRole("status")).toHaveTextContent("Preparando el JSON…");
    await act(async () => pending.resolve(FILE));
    expect(button()).toBeEnabled();
    expect(button()).toHaveTextContent("Descargar JSON");
    expect(button()).toHaveFocus();
  });

  it("does not take the focus from where the person moved it", async () => {
    const pending = deferred();
    setup(() => pending.promise);
    await userEvent.click(button());
    const other = document.body.appendChild(document.createElement("input"));
    other.focus();
    await act(async () => pending.resolve(FILE));
    expect(other).toHaveFocus();
    other.remove();
  });

  it("two clicks in the same tick send a single request", async () => {
    const pending = deferred();
    const download = jest.fn(() => pending.promise);
    const { save } = setup(download);
    const target = button();
    act(() => {
      fireEvent.click(target);
      fireEvent.click(target);
    });
    expect(download).toHaveBeenCalledTimes(1);
    await act(async () => pending.resolve(FILE));
    expect(save).toHaveBeenCalledTimes(1);
  });

  it.each([
    [new ApiError(403, "no_authority", "No tienes permiso para exportar."), "No tienes permiso para exportar."],
    [new ApiError(404, "sheet_not_found", "El proyecto aún no tiene ficha."), "El proyecto aún no tiene ficha."],
    [new ApiError(0, "network_error", "No se pudo conectar."), "No se pudo conectar."],
    [new Error("internal detail"), "Ocurrió un error inesperado. Inténtalo de nuevo."],
  ])("shows why it failed (%s) and can be retried", async (error, message) => {
    const download = jest.fn().mockRejectedValueOnce(error).mockResolvedValueOnce(FILE);
    const { save } = setup(download);
    await userEvent.click(button());
    expect(screen.getByRole("alert")).toHaveTextContent(`No se pudo descargar el JSON. ${message}`);
    expect(screen.queryByText(/internal detail/)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(save).not.toHaveBeenCalled();
    expect(button()).toBeEnabled();
    await userEvent.click(button());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(save).toHaveBeenCalledTimes(1);
  });

  it("a browser that cannot save the file is a message too", async () => {
    setup(jest.fn().mockResolvedValue(FILE), {
      save: () => {
        throw new Error("blocked");
      },
    });
    await userEvent.click(button());
    expect(screen.getByRole("alert")).toHaveTextContent("Ocurrió un error inesperado.");
    expect(button()).toBeEnabled();
  });

  it.each(["resolve", "reject"] as const)("leaving the screen aborts; a late %s saves nothing and logs no error", async (outcome) => {
    const consoleError = jest.spyOn(console, "error").mockImplementation(() => undefined);
    const pending = deferred();
    let signal: AbortSignal | undefined;
    const { save, unmount } = setup((_path, init) => {
      signal = init?.signal;
      return pending.promise;
    });
    await userEvent.click(button());
    expect(signal?.aborted).toBe(false);
    unmount();
    expect(signal?.aborted).toBe(true);
    await act(async () => (outcome === "resolve" ? pending.resolve(FILE) : pending.reject(new ApiError(0, "network_error", "x"))));
    expect(save).not.toHaveBeenCalled();
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });

  it("has no accessibility violations with an error", async () => {
    const { container } = setup(jest.fn().mockRejectedValue(new ApiError(403, "no_authority", "Sin permiso.")));
    await userEvent.click(button());
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
    expect(await axe(container)).toHaveNoViolations();
  });
});
