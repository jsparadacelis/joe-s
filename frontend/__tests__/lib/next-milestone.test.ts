import { ApiError } from "@/lib/api";
import {
  MILESTONE_FIELD_FROM_API,
  MILESTONE_NAME_MAX,
  fetchNextMilestone,
  milestoneDaysOverdue,
  milestoneOverdueText,
  todayIsoDate,
  saveNextMilestone,
  validateNextMilestone,
} from "@/lib/next-milestone";

describe("fetchNextMilestone", () => {
  it("calls GET /api/projects/{code}/next-milestone and maps it to camelCase", async () => {
    const request = jest.fn().mockResolvedValue({ name: "Review (sample)", due_on: "2026-12-10", can_edit: true });
    const result = await fetchNextMilestone("PRY-2026-001", request);
    expect(request).toHaveBeenCalledWith("/api/projects/PRY-2026-001/next-milestone");
    expect(result).toEqual({ name: "Review (sample)", dueOn: "2026-12-10", canEdit: true });
  });

  it("keeps an empty milestone as nulls", async () => {
    const request = jest.fn().mockResolvedValue({ name: null, due_on: null, can_edit: false });
    expect(await fetchNextMilestone("PRY-2026-001", request)).toEqual({ name: null, dueOn: null, canEdit: false });
  });

  it("encodes the project code", async () => {
    const request = jest.fn().mockResolvedValue({ name: null, due_on: null, can_edit: false });
    await fetchNextMilestone("A/B", request);
    expect(request).toHaveBeenCalledWith("/api/projects/A%2FB/next-milestone");
  });
});

describe("saveNextMilestone", () => {
  it("sends PUT with name and due_on and returns the saved milestone", async () => {
    const request = jest.fn().mockResolvedValue({ name: "Review", due_on: "2026-12-10", can_edit: true });
    const saved = await saveNextMilestone("PRY-2026-001", { name: "Review", dueOn: "2026-12-10" }, request);
    expect(request).toHaveBeenCalledWith("/api/projects/PRY-2026-001/next-milestone", {
      method: "PUT",
      body: { name: "Review", due_on: "2026-12-10" },
    });
    expect(saved).toEqual({ name: "Review", dueOn: "2026-12-10", canEdit: true });
  });

  it("lets API errors through", async () => {
    const error = new ApiError(403, "no_authority", "No tienes autoridad.");
    const request = jest.fn().mockRejectedValue(error);
    await expect(saveNextMilestone("PRY-2026-001", { name: "R", dueOn: "2026-12-10" }, request)).rejects.toBe(error);
  });
});

describe("validateNextMilestone (same messages as the API)", () => {
  it("accepts a name and a date, including a past one (an overdue milestone)", () => {
    expect(validateNextMilestone({ name: "Review", dueOn: "2020-01-01" })).toEqual({});
  });

  it("requires the name, ignoring surrounding spaces", () => {
    expect(validateNextMilestone({ name: "   ", dueOn: "2026-12-10" })).toEqual({ name: "El campo «Nombre» es obligatorio." });
  });

  it("limits the name to 200 characters", () => {
    expect(MILESTONE_NAME_MAX).toBe(200);
    expect(validateNextMilestone({ name: "x".repeat(201), dueOn: "2026-12-10" })).toEqual({
      name: "El campo «Nombre» no es válido: admite como máximo 200 caracteres.",
    });
    expect(validateNextMilestone({ name: "x".repeat(200), dueOn: "2026-12-10" })).toEqual({});
  });

  it("requires the date", () => {
    expect(validateNextMilestone({ name: "Review", dueOn: "" })).toEqual({ dueOn: "El campo «Fecha» es obligatorio." });
  });

  it("rejects a date that does not exist or is badly formed", () => {
    expect(validateNextMilestone({ name: "Review", dueOn: "2026-02-30" })).toEqual({
      dueOn: "El campo «Fecha» no es válido: no es una fecha existente.",
    });
    expect(validateNextMilestone({ name: "Review", dueOn: "10/12/2026" })).toEqual({
      dueOn: "El campo «Fecha» no es válido: debe ser una fecha con formato aaaa-mm-dd.",
    });
  });

  it("reports both fields at once", () => {
    expect(Object.keys(validateNextMilestone({ name: "", dueOn: "" }))).toEqual(["name", "dueOn"]);
  });

  it("maps the API fields onto the form fields", () => {
    expect(MILESTONE_FIELD_FROM_API).toEqual({ name: "name", due_on: "dueOn" });
  });
});

describe("milestoneDaysOverdue (RGB-11 B2)", () => {
  const TODAY = "2026-12-10";

  it.each([
    ["yesterday", "2026-12-09", 1],
    ["three days ago", "2026-12-07", 3],
    ["across a month boundary", "2026-11-30", 10],
    ["across a year boundary", "2025-12-10", 365],
  ])("%s is overdue by the number of days", (_label, dueOn, expected) => {
    expect(milestoneDaysOverdue(dueOn, TODAY)).toBe(expected);
  });

  it("a milestone due today is not overdue", () => {
    expect(milestoneDaysOverdue("2026-12-10", TODAY)).toBe(0);
  });

  it("a future milestone is not overdue", () => {
    expect(milestoneDaysOverdue("2026-12-11", TODAY)).toBe(0);
    expect(milestoneDaysOverdue("2027-06-01", TODAY)).toBe(0);
  });

  it("without a date there is nothing overdue", () => {
    expect(milestoneDaysOverdue(null, TODAY)).toBe(0);
  });

  it("counts calendar days across a DST change", () => {
    expect(milestoneDaysOverdue("2026-03-28", "2026-03-30")).toBe(2);
    expect(milestoneDaysOverdue("2026-10-24", "2026-10-26")).toBe(2);
  });
});

describe("milestoneOverdueText (RGB-11 B2)", () => {
  it("is singular for one day, masculine («el hito»)", () => {
    expect(milestoneOverdueText(1)).toBe("Vencido hace 1 día");
  });

  it("is plural for any other number", () => {
    expect(milestoneOverdueText(2)).toBe("Vencido hace 2 días");
    expect(milestoneOverdueText(30)).toBe("Vencido hace 30 días");
  });
});

describe("todayIsoDate (RGB-11 B2)", () => {
  it("formats the LOCAL date of the given instant as yyyy-mm-dd, with zero padding", () => {
    expect(todayIsoDate(new Date(2026, 0, 5, 23, 59))).toBe("2026-01-05");
    expect(todayIsoDate(new Date(2026, 11, 10, 0, 1))).toBe("2026-12-10");
  });
});
