/**
 * RGB-35 contract of `@/components/project/preliminary/PreliminaryPromotePanel` (to be created):
 *   <PreliminaryPromotePanel preliminaryPackage promote? onPromoted? />
 *     promote?: () => Promise<PromotePreliminaryResult>  default: promotePreliminaryPackage(preliminaryPackage.code)
 *     onPromoted?: (result) => void   called once on success (the parent swaps in result.package)
 *   Renders <section aria-label="Promoción a Proyecto básico"> with a list (aria-label «Requisitos») of the four points,
 *   in this order: «Alternativas estudiadas», «Coste objetivo», «Materialidad e imágenes», «Aprobación del cliente».
 *   Each <li> has the label and, as text (not only colour), «Cumplido» or «Falta», from completeness.alternatives_studied,
 *   target_cost_set, materiality_links_added and client_approval_recorded.
 *   Button «Promover a 4 · Proyecto básico»: enabled only with permissions.can_promote (the server decides); otherwise
 *   disabled with a visible reason as its aria-describedby: missing points -> «Falta 1 requisito» / «Faltan N requisitos»;
 *   nothing missing but !can_promote -> «Solo el director de proyecto de este proyecto puede promover».
 *   Click -> role="group" «Confirmar promoción» with «Al promover a 4 · Proyecto básico, el paquete de anteproyecto quedará
 *   congelado como versión 1 y no se podrá editar.»; focus on «Confirmar promoción»; «Cancelar» and Escape close it and
 *   return focus to the promote button. Sending: «Promoviendo…», buttons disabled, a double click sends once.
 *   Success -> role="status" focused «El paquete de anteproyecto v1 quedó congelado y el proyecto pasó a Proyecto básico»
 *   plus link «Ir a Proyecto básico» to /projects/{code}/phase/4; onPromoted(result) and router.refresh() once.
 *   ApiError -> role="alert" focused with the message (+ `missing` as list items); confirmation stays, usable again.
 *   409 package_not_editable -> only the alert and «Recargar» (router.refresh()).
 *   A frozen package (frozen_version !== null) with no promotion made here renders nothing.
 */
const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { PreliminaryPromotePanel } from "@/components/project/preliminary/PreliminaryPromotePanel";
import { ApiError } from "@/lib/api";
import type { PreliminaryPackage, PromotePreliminaryResult } from "@/lib/preliminary";
import {
  API_PACKAGE_COMPLETE,
  API_PACKAGE_EDITOR_ONLY,
  API_PACKAGE_EMPTY,
  API_PACKAGE_FROZEN,
  API_PACKAGE_INCOMPLETE,
  API_PROMOTE_PACKAGE_RESULT,
  preliminary,
} from "../../../helpers/preliminary-fixtures";

beforeEach(() => mockRefresh.mockClear());

const asPackage = (p: unknown) => p as PreliminaryPackage;
const RESULT = API_PROMOTE_PACKAGE_RESULT as unknown as PromotePreliminaryResult;
const PROMOTE = "Promover a 4 · Proyecto básico";
const SUCCESS = "El paquete de anteproyecto v1 quedó congelado y el proyecto pasó a Proyecto básico";
const LABELS = ["Alternativas estudiadas", "Coste objetivo", "Materialidad e imágenes", "Aprobación del cliente"];

function setup(source: unknown = API_PACKAGE_COMPLETE, promote: jest.Mock = jest.fn().mockResolvedValue(RESULT), onPromoted = jest.fn()) {
  const user = userEvent.setup();
  const view = render(<PreliminaryPromotePanel preliminaryPackage={asPackage(source)} promote={promote} onPromoted={onPromoted} />);
  return { user, promote, onPromoted, ...view };
}
const promoteButton = () => screen.getByRole("button", { name: PROMOTE });
const requirement = (name: string) =>
  within(screen.getByRole("list", { name: "Requisitos" })).getByText(name, { exact: false }).closest("li") as HTMLElement;
const deferred = () => {
  let resolve!: (v: PromotePreliminaryResult) => void;
  const promise = new Promise<PromotePreliminaryResult>((res) => (resolve = res));
  return { promise, resolve };
};
const failing = (status: number, code: string, message: string, missing?: string[]) =>
  jest.fn().mockRejectedValue(new ApiError(status, code, message, undefined, missing));

describe("<PreliminaryPromotePanel> checklist", () => {
  it("is a region named after the target phase, with the four points in order", () => {
    setup();
    expect(screen.getByRole("region", { name: "Promoción a Proyecto básico" })).toBeInTheDocument();
    const items = within(screen.getByRole("list", { name: "Requisitos" })).getAllByRole("listitem");
    expect(items).toHaveLength(4);
    LABELS.forEach((label, i) => expect(items[i]).toHaveTextContent(label));
  });

  it("a complete package has every point «Cumplido»", () => {
    setup();
    for (const label of LABELS) {
      expect(requirement(label)).toHaveTextContent("Cumplido");
      expect(requirement(label)).not.toHaveTextContent("Falta");
    }
  });

  it("an empty package has every point «Falta»", () => {
    setup(API_PACKAGE_EMPTY);
    for (const label of LABELS) expect(requirement(label)).toHaveTextContent("Falta");
  });

  it("marks each point from its own flag", () => {
    setup(API_PACKAGE_INCOMPLETE);
    expect(requirement("Alternativas estudiadas")).toHaveTextContent("Cumplido");
    expect(requirement("Coste objetivo")).toHaveTextContent("Falta");
    expect(requirement("Materialidad e imágenes")).toHaveTextContent("Cumplido");
    expect(requirement("Aprobación del cliente")).toHaveTextContent("Falta");
  });

  it("the idle panel has no status nor alert", () => {
    setup();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("<PreliminaryPromotePanel> button", () => {
  it("is enabled when the server says can_promote, with no reason", () => {
    setup();
    expect(promoteButton()).toBeEnabled();
    expect(promoteButton()).not.toHaveAttribute("aria-describedby");
  });

  it("plural reason when several points are missing", () => {
    setup(API_PACKAGE_INCOMPLETE);
    expect(promoteButton()).toBeDisabled();
    expect(promoteButton()).toHaveAccessibleDescription("Faltan 2 requisitos");
  });

  it("singular reason when one is missing", () => {
    setup(preliminary({ completeness: { missing: ["Coste objetivo"], target_cost_set: false, complete: false }, permissions: { can_promote: false } }));
    expect(promoteButton()).toHaveAccessibleDescription("Falta 1 requisito");
  });

  it("four missing", () => {
    setup(API_PACKAGE_EMPTY);
    expect(promoteButton()).toHaveAccessibleDescription("Faltan 4 requisitos");
  });

  it("complete but only an editor: the reason names the project director", () => {
    setup(API_PACKAGE_EDITOR_ONLY);
    expect(promoteButton()).toBeDisabled();
    expect(promoteButton()).toHaveAccessibleDescription("Solo el director de proyecto de este proyecto puede promover");
    expect(screen.getByText("Solo el director de proyecto de este proyecto puede promover")).toBeVisible();
  });

  it("a disabled button sends nothing", async () => {
    const { user, promote } = setup(API_PACKAGE_INCOMPLETE);
    await user.click(promoteButton());
    expect(promote).not.toHaveBeenCalled();
    expect(screen.queryByRole("group", { name: "Confirmar promoción" })).not.toBeInTheDocument();
  });

  it("the front does not decide permissions: can_promote true wins over the checklist", () => {
    setup(preliminary({ completeness: { missing: ["Coste objetivo"], target_cost_set: false, complete: false }, permissions: { can_promote: true } }));
    expect(promoteButton()).toBeEnabled();
  });
});

describe("<PreliminaryPromotePanel> confirmation", () => {
  it("click opens the confirmation focused on «Confirmar promoción», sending nothing", async () => {
    const { user, promote } = setup();
    await user.click(promoteButton());
    const group = screen.getByRole("group", { name: "Confirmar promoción" });
    expect(group).toHaveTextContent(
      "Al promover a 4 · Proyecto básico, el paquete de anteproyecto quedará congelado como versión 1 y no se podrá editar.",
    );
    await waitFor(() => expect(within(group).getByRole("button", { name: "Confirmar promoción" })).toHaveFocus());
    expect(promote).not.toHaveBeenCalled();
  });

  it("Cancelar closes it and returns focus to the promote button", async () => {
    const { user, promote } = setup();
    await user.click(promoteButton());
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("group", { name: "Confirmar promoción" })).not.toBeInTheDocument();
    await waitFor(() => expect(promoteButton()).toHaveFocus());
    expect(promote).not.toHaveBeenCalled();
  });

  it("Escape closes it and returns focus to the promote button", async () => {
    const { user } = setup();
    await user.click(promoteButton());
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("group", { name: "Confirmar promoción" })).not.toBeInTheDocument();
    await waitFor(() => expect(promoteButton()).toHaveFocus());
  });
});

describe("<PreliminaryPromotePanel> promoting", () => {
  it("confirming sends once, shows the success focused with a link to phase 4 and notifies the parent", async () => {
    const { user, promote, onPromoted } = setup();
    await user.click(promoteButton());
    await user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(SUCCESS);
    await waitFor(() => expect(status).toHaveFocus());
    expect(screen.getByRole("link", { name: "Ir a Proyecto básico" })).toHaveAttribute("href", "/projects/PRY-2026-001/phase/4");
    expect(promote).toHaveBeenCalledTimes(1);
    expect(onPromoted).toHaveBeenCalledWith(RESULT);
    expect(mockRefresh).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: PROMOTE })).not.toBeInTheDocument();
  });

  it("encodes the project code in the link", async () => {
    const result = { ...API_PROMOTE_PACKAGE_RESULT, code: "A/B C" };
    const { user } = setup(preliminary({ code: "A/B C" }), jest.fn().mockResolvedValue(result));
    await user.click(promoteButton());
    await user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    expect(await screen.findByRole("link", { name: "Ir a Proyecto básico" })).toHaveAttribute("href", "/projects/A%2FB%20C/phase/4");
  });

  it("while sending: «Promoviendo…», disabled buttons and a double click sends once", async () => {
    const pending = deferred();
    const { user, promote } = setup(API_PACKAGE_COMPLETE, jest.fn().mockReturnValue(pending.promise));
    await user.click(promoteButton());
    await user.dblClick(screen.getByRole("button", { name: "Confirmar promoción" }));
    expect(promote).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Promoviendo…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeDisabled();
    pending.resolve(RESULT);
    expect(await screen.findByRole("status")).toHaveTextContent(SUCCESS);
  });
});

describe("<PreliminaryPromotePanel> errors", () => {
  async function confirmWith(promote: jest.Mock) {
    const view = setup(API_PACKAGE_COMPLETE, promote);
    await view.user.click(promoteButton());
    await view.user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    return view;
  }

  it("403: focused alert with the server message, confirmation stays, usable again", async () => {
    const message = "No tienes autoridad para esta acción en la fase 3. Pueden hacerlo: Director de proyecto.";
    const { promote, user } = await confirmWith(failing(403, "no_authority", message));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    await waitFor(() => expect(alert).toHaveFocus());
    expect(screen.getByRole("button", { name: "Confirmar promoción" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    expect(promote).toHaveBeenCalledTimes(2);
  });

  it("422 incomplete_deliverable: the message and every missing point as a list", async () => {
    const missing = ["Coste objetivo", "Aprobación del cliente"];
    await confirmWith(failing(422, "incomplete_deliverable", "El paquete de anteproyecto no está listo para promover: faltan 2 requisitos.", missing));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("faltan 2 requisitos");
    expect(within(alert).getAllByRole("listitem").map((i) => i.textContent)).toEqual(missing);
    await waitFor(() => expect(alert).toHaveFocus());
  });

  it("409 package_not_editable: only the alert and «Recargar» remain", async () => {
    const message = "El paquete de anteproyecto solo se puede editar o promover en la fase 3.";
    const { user } = await confirmWith(failing(409, "package_not_editable", message));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(screen.queryByRole("button", { name: PROMOTE })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Confirmar promoción" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recargar" }));
    expect(mockRefresh).toHaveBeenCalledTimes(1);
  });

  it("a non-ApiError failure shows the generic Spanish message and nothing is notified", async () => {
    const { onPromoted } = await confirmWith(jest.fn().mockRejectedValue(new Error("boom")));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ocurrió un error inesperado. Inténtalo de nuevo.");
    expect(onPromoted).not.toHaveBeenCalled();
    expect(mockRefresh).not.toHaveBeenCalled();
  });
});

describe("<PreliminaryPromotePanel> frozen", () => {
  it("renders nothing for a frozen package", () => {
    const { container } = setup(API_PACKAGE_FROZEN);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("<PreliminaryPromotePanel> accessibility", () => {
  it("no violations idle, disabled, confirming, with an error and after success", async () => {
    const first = setup();
    expect(await axe(first.container)).toHaveNoViolations();
    await first.user.click(promoteButton());
    expect(await axe(first.container)).toHaveNoViolations();
    first.unmount();
    const second = setup(API_PACKAGE_EDITOR_ONLY);
    expect(await axe(second.container)).toHaveNoViolations();
    second.unmount();
    const third = setup(API_PACKAGE_COMPLETE, failing(422, "incomplete_deliverable", "No listo.", ["Coste objetivo"]));
    await third.user.click(promoteButton());
    await third.user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    await screen.findByRole("alert");
    expect(await axe(third.container)).toHaveNoViolations();
    third.unmount();
    const fourth = setup();
    await fourth.user.click(promoteButton());
    await fourth.user.click(screen.getByRole("button", { name: "Confirmar promoción" }));
    await screen.findByRole("status");
    expect(await axe(fourth.container)).toHaveNoViolations();
  });
});

describe("<PreliminaryPromotePanel> layout (design system «Noche»: two-column action block)", () => {
  it("titles the checklist with the count and the target phase", () => {
    setup();
    expect(screen.getByText("Todos los requisitos cumplidos para promover a 4 · Proyecto básico")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Requisitos cumplidos" })).toBeInTheDocument();
  });

  it("puts the promote button in the group of actions", () => {
    setup();
    const actions = screen.getByRole("group", { name: "Acciones de promoción" });
    expect(within(actions).getByRole("button", { name: PROMOTE })).toBeInTheDocument();
  });
});
