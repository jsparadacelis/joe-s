import { THEME_STORAGE_KEY, nextTheme, resolveTheme } from "@/lib/theme";

describe("theme", () => {
  it("stores the choice under the rgb-theme key", () => {
    expect(THEME_STORAGE_KEY).toBe("rgb-theme");
  });

  it("switches light to dark and dark to light", () => {
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("light");
  });

  it("uses a valid stored choice over the system preference", () => {
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("falls back to the system preference without a valid stored choice", () => {
    expect(resolveTheme(null, true)).toBe("dark");
    expect(resolveTheme(null, false)).toBe("light");
    expect(resolveTheme("auto", true)).toBe("dark");
    expect(resolveTheme("", false)).toBe("light");
  });
});
