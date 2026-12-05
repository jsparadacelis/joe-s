/**
 * RGB-53 review fix 2 · contract for `canInvite(role)` in `@/lib/me`:
 *   true only for "partner" and "director"; false for any other role, unknown codes, null and undefined.
 *   The server still decides (403); this only hides a button that would not work.
 */
import { canInvite } from "@/lib/me";

describe("canInvite", () => {
  it.each(["partner", "director"])("lets %s invite", (role) => {
    expect(canInvite(role)).toBe(true);
  });

  it.each(["architect", "project_director", "technical_lead", "site_collaborator", "administration", "intern", ""])(
    "does not let %p invite",
    (role) => {
      expect(canInvite(role)).toBe(false);
    },
  );

  it("does not let a missing role invite", () => {
    expect(canInvite(null)).toBe(false);
    expect(canInvite(undefined)).toBe(false);
  });

  it("does not match roles loosely (case or prototype keys)", () => {
    expect(canInvite("Partner")).toBe(false);
    expect(canInvite("toString")).toBe(false);
  });
});
