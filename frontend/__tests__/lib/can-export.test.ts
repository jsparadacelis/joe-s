/** RGB-44 · only a partner and a director may export; the server still decides (403). */
import { canExport } from "@/lib/me";

describe("canExport", () => {
  it.each(["partner", "director"])("lets %s export", (role) => {
    expect(canExport(role)).toBe(true);
  });

  it.each(["project_director", "technical_lead", "architect", "site_collaborator", "administration", "Partner", "toString", "", null, undefined])(
    "does not let %p export",
    (role) => {
      expect(canExport(role)).toBe(false);
    },
  );
});
