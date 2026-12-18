import { Bell } from "lucide-react";
import { NAV_ITEMS, findNavItem } from "@/lib/nav";

describe("nav", () => {
  // RGB-21 adds «Avisos» (/notices) right after «Por promover».
  it("defines the sections of the plan, with «Avisos» after «Por promover»", () => {
    expect(NAV_ITEMS.map((i) => i.href)).toEqual([
      "/portfolio", "/projects", "/to-promote", "/notices", "/weekly-report", "/settings",
    ]);
  });

  it("finds the item by exact route or subroute", () => {
    expect(findNavItem("/projects")?.label).toBe("Proyectos");
    expect(findNavItem("/projects/abc")?.label).toBe("Proyectos");
    expect(findNavItem("/projectsx")).toBeUndefined();
  });

  it("«Avisos» links /notices with the Bell icon", () => {
    const item = findNavItem("/notices");
    expect(item?.label).toBe("Avisos");
    expect(item?.icon).toBe(Bell);
  });
});
