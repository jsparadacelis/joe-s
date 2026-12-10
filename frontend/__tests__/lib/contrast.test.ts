import { readFileSync } from "node:fs";
import { join } from "node:path";

const css = readFileSync(join(process.cwd(), "app/globals.css"), "utf8");

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`No se encontró el bloque ${selector}`);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1], m[2]]));
}

const themes = {
  light: block(":root"),
  dark: block(':root[data-theme="dark"]'),
  "dark (system)": block(':root:not([data-theme="light"])'),
};

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(a: string, b: string): number {
  const [hi, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (low + 0.05);
}

// [text, background] as combined in the components.
const PAIRS: [string, string][] = [
  ["ink", "bg"],
  ["ink", "surface"],
  ["ink-2", "surface"],
  ["ink", "surface-2"],
  ["ink-2", "surface-2"],
  ["muted", "bg"],
  ["muted", "surface"],
  ["muted", "surface-2"],
  ["muted", "off-soft"],
  ["bg", "ink"],
  ["side-ink", "side"],
  ["side-muted", "side"],
  ["side-ink", "side-active"],
  ["on-point", "point"],
  ["ok", "ok-soft"],
  ["warn", "warn-soft"],
  ["bad", "bad-soft"],
  ["point", "point-soft"],
  ["point", "bg"],
  ["point", "surface"],
];

describe("WCAG AA contrast (4.5:1) of the tokens", () => {
  it("the dark theme by media query matches data-theme=dark", () => {
    expect(themes["dark (system)"]).toEqual(themes.dark);
  });

  it("all tokens are defined in both themes", () => {
    expect(Object.keys(themes.dark).sort()).toEqual(Object.keys(themes.light).sort());
  });

  describe.each(Object.entries(themes))("theme %s", (_themeName, tokens) => {
    it.each(PAIRS)("%s on %s", (fg, bg) => {
      expect(ratio(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(4.5);
    });
  });
});

// Non-text contrast (WCAG 1.4.11, >= 3:1, no exceptions) of the focus indicator.
const FOCUS_PAIRS: [string, string][] = [
  ["focus", "bg"],
  ["focus", "surface"],
  ["focus", "surface-2"],
  ["focus-on-side", "side"],
  ["focus-on-side", "side-active"],
];

describe("non-text contrast (3:1) of the focus", () => {
  describe.each(Object.entries(themes))("theme %s", (_themeName, tokens) => {
    it.each(FOCUS_PAIRS)("%s on %s", (fg, bg) => {
      expect(ratio(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(3);
    });
  });
});

// Control edges (inputs, selects, default buttons) need 3:1 against what they sit on (WCAG 1.4.11).
const CONTROL_PAIRS: [string, string][] = [
  ["control", "bg"],
  ["control", "surface"],
];

describe("non-text contrast (3:1) of control borders", () => {
  describe.each(Object.entries(themes))("theme %s", (_themeName, tokens) => {
    it.each(CONTROL_PAIRS)("%s on %s", (fg, bg) => {
      expect(ratio(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(3);
    });
  });
});

// Values from the «RGB Proyectos · Noche» design system (2026-12), which replaced the RGB-6 palette:
// [Día (light), Noche (dark)].
const PLAN: Record<string, [string, string]> = {
  bg: ["#F4F5F7", "#0F1115"], surface: ["#FFFFFF", "#171A21"], "surface-2": ["#EEF0F3", "#222631"],
  hair: ["#E3E5EA", "#2A2F3A"], line: ["#C9CDD6", "#3A4050"], control: ["#7D8391", "#6E7688"],
  ink: ["#14161B", "#E8EAEE"], "ink-2": ["#3A3F4B", "#C3C8D1"], muted: ["#5B6170", "#9AA1AE"],
  point: ["#14161B", "#F2F3F5"], "point-soft": ["#E6E8EC", "#2A2E38"], "on-point": ["#FFFFFF", "#0F1115"],
  ok: ["#137036", "#5FD39A"], "ok-soft": ["#E3F4E8", "#17302A"],
  warn: ["#8A5A00", "#F5C451"], "warn-soft": ["#FDF3DA", "#33290F"],
  bad: ["#C81E3A", "#FF7A8A"], "bad-soft": ["#FCE7EA", "#3A1A22"],
  off: ["#8A909C", "#8A919E"], "off-soft": ["#EEF0F3", "#222631"],
  side: ["#0B0D10", "#0B0D10"], "side-ink": ["#E8EAEE", "#E8EAEE"],
  "side-muted": ["#9AA1AE", "#9AA1AE"], "side-active": ["#1F232C", "#1F232C"],
  focus: ["#14161B", "#F2F3F5"], "focus-on-side": ["#F2F3F5", "#F2F3F5"],
};

describe("token values according to the plan table", () => {
  it.each(Object.entries(PLAN))("%s", (name, [light, dark]) => {
    expect(themes.light[name]?.toLowerCase()).toBe(light.toLowerCase());
    expect(themes.dark[name]?.toLowerCase()).toBe(dark.toLowerCase());
  });
});
