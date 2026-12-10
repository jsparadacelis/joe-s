/**
 * E5 · RGB-32 audit fix: after «Obtener datos técnicos» the promote panel must stop saying «Falta: Datos técnicos
 * obtenidos» without a reload. `<BriefScreen reload?>` listens to `TechnicalDataSync`: each change of the technical data
 * fetches the brief again (default getBrief) and takes what the server calculates (completeness, permissions, technical
 * data), keeping what the person is typing in the form.
 */
const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh: mockRefresh }) }));

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BriefScreen } from "@/components/project/brief/BriefScreen";
import { TechnicalDataSync, useTechnicalDataChanged } from "@/components/project/technical-data/TechnicalDataSync";
import type { Brief } from "@/lib/brief";
import { API_BRIEF_NO_TECHNICAL_DATA, brief } from "../../../helpers/brief-fixtures";

const NO_DATA = API_BRIEF_NO_TECHNICAL_DATA as Brief;
const WITH_DATA = brief({
  completeness: { missing: [], technical_data_obtained: true, technical_data_queried: true, client_approval_recorded: false, complete: false },
  fields: { client_approval: "pending" },
  permissions: { can_promote: false },
}) as Brief;

function Notifier() {
  const changed = useTechnicalDataChanged();
  return <button onClick={changed}>Datos cambiados</button>;
}

function requirement(label: string) {
  const list = screen.getByRole("list", { name: "Requisitos" });
  return within(list).getByText(label).closest("li")!;
}

function setup(reload: jest.Mock) {
  const user = userEvent.setup();
  render(
    <TechnicalDataSync>
      <Notifier />
      <BriefScreen brief={NO_DATA} reload={reload} />
    </TechnicalDataSync>,
  );
  return { user };
}

describe("<BriefScreen> follows the technical data", () => {
  it("does not fetch the brief until the technical data change", () => {
    const reload = jest.fn().mockResolvedValue(WITH_DATA);
    setup(reload);
    expect(reload).not.toHaveBeenCalled();
    expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Falta");
  });

  it("a change in the technical data updates the promote panel without a reload", async () => {
    const reload = jest.fn().mockResolvedValue(WITH_DATA);
    const { user } = setup(reload);
    await user.click(screen.getByRole("button", { name: "Datos cambiados" }));
    await waitFor(() => expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Cumplido"));
    expect(reload).toHaveBeenCalledTimes(1);
    expect(mockRefresh).not.toHaveBeenCalled();
  });

  it("keeps what the person is typing in the form", async () => {
    const reload = jest.fn().mockResolvedValue(WITH_DATA);
    const { user } = setup(reload);
    await user.type(screen.getByLabelText("Alineación"), "Borrador sin guardar");
    await user.click(screen.getByRole("button", { name: "Datos cambiados" }));
    await waitFor(() => expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Cumplido"));
    expect(screen.getByLabelText("Alineación")).toHaveValue("Borrador sin guardar");
  });

  it("a failed reload leaves the panel as it was", async () => {
    const reload = jest.fn().mockRejectedValue(new Error("network"));
    const { user } = setup(reload);
    await user.click(screen.getByRole("button", { name: "Datos cambiados" }));
    await waitFor(() => expect(reload).toHaveBeenCalled());
    expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Falta");
  });

  it("only the latest answer wins when changes overlap", async () => {
    let first!: (b: Brief) => void;
    const reload = jest
      .fn()
      .mockImplementationOnce(() => new Promise<Brief>((resolve) => (first = resolve)))
      .mockResolvedValueOnce(WITH_DATA);
    const { user } = setup(reload);
    await user.click(screen.getByRole("button", { name: "Datos cambiados" }));
    await user.click(screen.getByRole("button", { name: "Datos cambiados" }));
    await waitFor(() => expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Cumplido"));
    first(NO_DATA);
    await new Promise((r) => setTimeout(r, 0));
    expect(requirement("Datos técnicos obtenidos")).toHaveTextContent("Cumplido");
  });
});
