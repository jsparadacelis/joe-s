export const THEME_STORAGE_KEY = "rgb-theme";

export type Theme = "light" | "dark";

/** Narrows an arbitrary stored value to a theme this app can apply. */
export function isTheme(value: string | null | undefined): value is Theme {
  return value === "light" || value === "dark";
}

/** The theme a click should switch to when the visible one is `current`. */
export function nextTheme(current: Theme): Theme {
  return current === "dark" ? "light" : "dark";
}

/** A valid saved choice wins; otherwise the operating system decides. */
export function resolveTheme(stored: string | null | undefined, prefersDark: boolean): Theme {
  if (isTheme(stored)) return stored;
  return prefersDark ? "dark" : "light";
}
