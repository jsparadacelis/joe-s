import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { PortfolioFilters } from "@/components/portfolio/PortfolioFilters";
import { ALL_FILTER, NO_OWNER_FILTER, type OwnerOption, type PortfolioFilter } from "@/lib/portfolio";

// RGB-11 (B4): the options are {id, label} pairs; the filter value is the id.
const OWNERS: OwnerOption[] = [
  { id: "id-ana", label: "Ana Test" },
  { id: "id-beto", label: "Beto Test" },
  { id: "id-carla", label: "Carla Test" },
];
const LABELS = OWNERS.map((o) => o.label);
const NONE: PortfolioFilter = { status: ALL_FILTER, owner: ALL_FILTER };

const optionNames = (select: HTMLElement) => within(select).getAllByRole("option").map((o) => o.textContent);

describe("PortfolioFilters", () => {
  it("is a group named «Filtros de la cartera» with two labelled selects", () => {
    render(<PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />);
    const group = screen.getByRole("group", { name: "Filtros de la cartera" });
    expect(within(group).getByRole("combobox", { name: "Semáforo" })).toBeInTheDocument();
    expect(within(group).getByRole("combobox", { name: "Responsable" })).toBeInTheDocument();
  });

  it("the traffic-light select offers «Todos» plus the six statuses in Spanish (RGB-13 adds «Sin calcular»)", () => {
    render(<PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />);
    expect(optionNames(screen.getByRole("combobox", { name: "Semáforo" }))).toEqual([
      "Todos",
      "En plazo",
      "Atención",
      "Plan superado",
      "En pausa",
      "Sin plan",
      "Sin calcular",
    ]);
  });

  it("the owner select offers «Todos» plus the given owners in the given order", () => {
    render(<PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />);
    expect(optionNames(screen.getByRole("combobox", { name: "Responsable" }))).toEqual(["Todos", ...LABELS]);
  });

  it("shows the current value (controlled)", () => {
    render(<PortfolioFilters owners={OWNERS} value={{ status: "amber", owner: "id-beto" }} onChange={jest.fn()} />);
    expect(screen.getByRole("combobox", { name: "Semáforo" })).toHaveValue("amber");
    expect(screen.getByRole("combobox", { name: "Responsable" })).toHaveValue("id-beto");
  });

  it("with no filter both selects show «Todos» (value 'all')", () => {
    render(<PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />);
    expect(screen.getByRole("combobox", { name: "Semáforo" })).toHaveValue(ALL_FILTER);
    expect(screen.getByRole("combobox", { name: "Responsable" })).toHaveValue(ALL_FILTER);
  });

  it("changing the status calls onChange with the new status and keeps the owner", async () => {
    const onChange = jest.fn();
    render(<PortfolioFilters owners={OWNERS} value={{ status: ALL_FILTER, owner: "id-ana" }} onChange={onChange} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Semáforo" }), "En pausa");
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ status: "paused", owner: "id-ana" });
  });

  it("changing the owner calls onChange with the new owner and keeps the status", async () => {
    const onChange = jest.fn();
    render(<PortfolioFilters owners={OWNERS} value={{ status: "red", owner: ALL_FILTER }} onChange={onChange} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Responsable" }), "Carla Test");
    expect(onChange).toHaveBeenCalledWith({ status: "red", owner: "id-carla" });
  });

  it("going back to «Todos» emits the 'all' sentinel", async () => {
    const onChange = jest.fn();
    render(<PortfolioFilters owners={OWNERS} value={{ status: "green", owner: "id-ana" }} onChange={onChange} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Semáforo" }), "Todos");
    expect(onChange).toHaveBeenCalledWith({ status: ALL_FILTER, owner: "id-ana" });
  });

  it("the selects are reachable by keyboard in order", async () => {
    render(<PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />);
    await userEvent.tab();
    expect(screen.getByRole("combobox", { name: "Semáforo" })).toHaveFocus();
    await userEvent.tab();
    expect(screen.getByRole("combobox", { name: "Responsable" })).toHaveFocus();
  });

  it("no owners: still renders the select with only «Todos»", () => {
    render(<PortfolioFilters owners={[]} value={NONE} onChange={jest.fn()} />);
    expect(optionNames(screen.getByRole("combobox", { name: "Responsable" }))).toEqual(["Todos"]);
  });

  it("RGB-11 (B4): two options with the same label but different ids are two options with their own values", async () => {
    const onChange = jest.fn();
    const homonyms: OwnerOption[] = [
      { id: "id-1", label: "Ana Test" },
      { id: "id-2", label: "Ana Test (2)" },
    ];
    render(<PortfolioFilters owners={homonyms} value={NONE} onChange={onChange} />);
    const options = within(screen.getByRole("combobox", { name: "Responsable" })).getAllByRole("option");
    expect(options.map((o) => (o as HTMLOptionElement).value)).toEqual([ALL_FILTER, "id-1", "id-2"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Responsable" }), "Ana Test (2)");
    expect(onChange).toHaveBeenCalledWith({ status: ALL_FILTER, owner: "id-2" });
  });

  it("RGB-11 (B4): the «Sin responsable» option emits the NO_OWNER_FILTER sentinel", async () => {
    const onChange = jest.fn();
    render(
      <PortfolioFilters
        owners={[...OWNERS, { id: NO_OWNER_FILTER, label: "Sin responsable" }]}
        value={NONE}
        onChange={onChange}
      />,
    );
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Responsable" }), "Sin responsable");
    expect(onChange).toHaveBeenCalledWith({ status: ALL_FILTER, owner: NO_OWNER_FILTER });
  });

  it("no accessibility violations", async () => {
    const { container } = render(
      <main>
        <PortfolioFilters owners={OWNERS} value={NONE} onChange={jest.fn()} />
      </main>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });
});
