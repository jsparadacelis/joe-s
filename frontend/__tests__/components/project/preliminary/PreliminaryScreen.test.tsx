/**
 * RGB-35 contract of `@/components/project/preliminary/PreliminaryScreen` (client container, to be created):
 *   <PreliminaryScreen preliminaryPackage api? />
 *     preliminaryPackage: PreliminaryPackage (as the API, or the simulated API, sent it)
 *     api?: PreliminaryApi   default: preliminaryApiFor(preliminaryPackage.code) (simulated for PRY-EJ-*, HTTP otherwise)
 *   Renders <Panel title="Paquete de anteproyecto"> (h2). It holds the package in state (a new prop replaces it):
 *     - frozen_version !== null: the notice «Paquete de anteproyecto v{N} congelado · solo lectura», the read-only values,
 *       no promote panel, no form, no button;
 *     - live: <PreliminaryPromotePanel> (promote = api.promote(code)) and <PreliminaryForm> (save = api.save(code, ...)).
 *   After each successful save the screen reloads the package from the server (api.get(code)) and shows what it
 *   returns, so the checklist and the permissions are the server's.
 *   After promoting here, result.package replaces the state: the frozen notice, read-only values and the success message.
 */
const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { PreliminaryScreen } from "@/components/project/preliminary/PreliminaryScreen";
import { createSamplePreliminaryApi, type PreliminaryApi, type PreliminaryPackage } from "@/lib/preliminary";
import {
  API_PACKAGE_COMPLETE,
  API_PACKAGE_EDITOR_ONLY,
  API_PACKAGE_FROZEN,
  API_PACKAGE_INCOMPLETE,
  API_PACKAGE_READ_ONLY,
  API_PROMOTE_PACKAGE_RESULT,
  preliminary,
} from "../../../helpers/preliminary-fixtures";

beforeEach(() => mockRefresh.mockClear());

const asPackage = (p: unknown) => p as PreliminaryPackage;
const PROMOTE = "Promover a 4 · Proyecto básico";
const FROZEN_NOTICE = "Paquete de anteproyecto v1 congelado · solo lectura";
const FORM = "Paquete de anteproyecto";

function fakeApi(overrides: Partial<{ [K in keyof PreliminaryApi]: jest.Mock }> = {}) {
  return {
    get: jest.fn().mockResolvedValue(API_PACKAGE_COMPLETE),
    save: jest.fn().mockResolvedValue(API_PACKAGE_COMPLETE),
    promote: jest.fn().mockResolvedValue(API_PROMOTE_PACKAGE_RESULT),
    ...overrides,
  };
}

function setup(source: unknown, api = fakeApi()) {
  const user = userEvent.setup();
  const view = render(<PreliminaryScreen preliminaryPackage={asPackage(source)} api={api as unknown as PreliminaryApi} />);
  return { user, api, ...view };
}

describe("<PreliminaryScreen> phase 3, the project director", () => {
  it("has the heading, the promote panel and the editable form, without the frozen notice", () => {
    setup(API_PACKAGE_COMPLETE);
    expect(screen.getByRole("heading", { level: 2, name: "Paquete de anteproyecto" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Promoción a Proyecto básico" })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: FORM })).toBeInTheDocument();
    expect(screen.queryByText(FROZEN_NOTICE)).not.toBeInTheDocument();
  });

  it("saves through the api with the project code", async () => {
    const { user, api } = setup(API_PACKAGE_COMPLETE);
    await user.clear(screen.getByLabelText("Coste objetivo"));
    await user.type(screen.getByLabelText("Coste objetivo"), "300000");
    await user.click(screen.getByRole("button", { name: "Guardar paquete" }));
    await screen.findByText("Paquete guardado");
    expect(api.save).toHaveBeenCalledWith("PRY-2026-001", { fields: { target_cost: 300000 } });
  });

  it("after saving it reloads the package from the server and the checklist follows it", async () => {
    const reloaded = preliminary({ fields: { client_approval: { date: "2026-12-05", registered_by: "demo-user" } } });
    const api = fakeApi({
      save: jest.fn().mockResolvedValue(API_PACKAGE_INCOMPLETE),
      get: jest.fn().mockResolvedValue(reloaded),
    });
    const { user } = setup(API_PACKAGE_INCOMPLETE, api);
    expect(screen.getByRole("button", { name: PROMOTE })).toBeDisabled();
    await user.type(screen.getByLabelText("Coste objetivo"), "250000");
    await user.type(screen.getByLabelText("Aprobación del cliente"), "2026-12-05");
    await user.click(screen.getByRole("button", { name: "Guardar paquete" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("PRY-2026-001"));
    await waitFor(() => expect(screen.getByRole("button", { name: PROMOTE })).toBeEnabled());
  });

  it("promoting freezes it: notice, success message, read-only values and no form", async () => {
    const { user, api } = setup(API_PACKAGE_COMPLETE);
    await user.click(screen.getByRole("button", { name: PROMOTE }));
    await user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    expect(await screen.findByText("El paquete de anteproyecto v1 quedó congelado y el proyecto pasó a Proyecto básico")).toBeInTheDocument();
    expect(api.promote).toHaveBeenCalledWith("PRY-2026-001");
    expect(screen.getByText(FROZEN_NOTICE)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: FORM })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar paquete" })).not.toBeInTheDocument();
    expect(screen.getByText("Rehabilitación integral")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a Proyecto básico" })).toBeInTheDocument();
  });
});

describe("<PreliminaryScreen> other people in phase 3", () => {
  it("an editor without the promotion: the form, and the disabled button with its reason", () => {
    setup(API_PACKAGE_EDITOR_ONLY);
    expect(screen.getByRole("form", { name: FORM })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: PROMOTE })).toBeDisabled();
    expect(screen.getByText("Solo el director de proyecto de este proyecto puede promover")).toBeInTheDocument();
  });

  it("without edition: read-only values, no form, and still the checklist", () => {
    setup(API_PACKAGE_READ_ONLY);
    expect(screen.queryByRole("form", { name: FORM })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar paquete" })).not.toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Requisitos" })).toBeInTheDocument();
    expect(screen.getByText("Rehabilitación integral")).toBeInTheDocument();
  });
});

describe("<PreliminaryScreen> frozen (phase > 3)", () => {
  it("shows the notice and the read-only package, with no promote panel, form or button", () => {
    setup(API_PACKAGE_FROZEN);
    expect(screen.getByText(FROZEN_NOTICE)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Promoción a Proyecto básico" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form", { name: FORM })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("Rehabilitación integral")).toBeInTheDocument();
    expect(screen.getByText(/250\.000/)).toBeInTheDocument();
  });

  it("a new package prop replaces the held one", async () => {
    const view = setup(API_PACKAGE_COMPLETE);
    view.rerender(<PreliminaryScreen preliminaryPackage={asPackage(API_PACKAGE_FROZEN)} api={view.api as unknown as PreliminaryApi} />);
    await waitFor(() => expect(screen.getByText(FROZEN_NOTICE)).toBeInTheDocument());
  });
});

describe("<PreliminaryScreen> with the simulated API of the samples", () => {
  it("is interactive end to end without the network: fill, save, promote and freeze", async () => {
    const original = globalThis.fetch;
    const fetchMock = jest.fn();
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    try {
      const api = createSamplePreliminaryApi();
      const initial = await api.get("PRY-EJ-001");
      const user = userEvent.setup();
      render(<PreliminaryScreen preliminaryPackage={initial} api={api} />);
      const fill = async (label: string, value: string) => {
        await user.clear(screen.getByLabelText(label));
        await user.type(screen.getByLabelText(label), value);
      };
      await fill("Alternativas estudiadas", "Opción ficticia A");
      await fill("Coste objetivo", "180000");
      await fill("Materialidad e imágenes", "https://ejemplo.example/carpeta");
      await fill("Aprobación del cliente", "2026-12-01");
      await user.click(screen.getByRole("button", { name: "Guardar paquete" }));
      await waitFor(() => expect(screen.getByRole("button", { name: PROMOTE })).toBeEnabled());
      await user.click(screen.getByRole("button", { name: PROMOTE }));
      await user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
      expect(await screen.findByText(FROZEN_NOTICE)).toBeInTheDocument();
      expect(screen.getByText("Opción ficticia A")).toBeInTheDocument();
      expect(fetchMock).not.toHaveBeenCalled();
    } finally {
      globalThis.fetch = original;
    }
  });
});

describe("<PreliminaryScreen> accessibility", () => {
  it("no violations editable, read-only, frozen and after promoting", async () => {
    const editable = setup(API_PACKAGE_COMPLETE);
    expect(await axe(editable.container)).toHaveNoViolations();
    await editable.user.click(screen.getByRole("button", { name: PROMOTE }));
    await editable.user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    await screen.findByText(FROZEN_NOTICE);
    expect(await axe(editable.container)).toHaveNoViolations();
    editable.unmount();
    const readOnly = setup(API_PACKAGE_READ_ONLY);
    expect(await axe(readOnly.container)).toHaveNoViolations();
    readOnly.unmount();
    const frozen = setup(API_PACKAGE_FROZEN);
    expect(await axe(frozen.container)).toHaveNoViolations();
  });
});
