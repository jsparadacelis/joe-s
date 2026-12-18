import { readFileSync } from "node:fs";
import { join } from "node:path";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { THEME_STORAGE_KEY } from "@/lib/theme";

const DARK_MEDIA = "(prefers-color-scheme: dark)";

function mockSystemTheme(dark: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: jest.fn((query: string) => ({
      matches: query === DARK_MEDIA ? dark : false,
      media: query,
      onchange: null,
      addListener: jest.fn(),
      removeListener: jest.fn(),
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
      dispatchEvent: jest.fn(),
    })),
  });
}

const htmlTheme = () => document.documentElement.getAttribute("data-theme");
const storedTheme = () => window.localStorage.getItem(THEME_STORAGE_KEY);

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  mockSystemTheme(false);
});

describe("ThemeToggle", () => {
  it("shows a moon and switches the page to dark on click", async () => {
    const user = userEvent.setup();
    render(<ThemeToggle />);

    const button = screen.getByRole("button", { name: "Cambiar a tema oscuro" });
    expect(button).not.toHaveAttribute("aria-pressed");
    expect(button).toHaveTextContent("Tema oscuro");
    expect(button.querySelector(".lucide-moon")).toBeInTheDocument();

    await user.click(button);

    expect(htmlTheme()).toBe("dark");
    expect(storedTheme()).toBe("dark");
    const darkButton = screen.getByRole("button", { name: "Cambiar a tema claro" });
    expect(darkButton).toHaveTextContent("Tema claro");
    expect(darkButton.querySelector(".lucide-sun")).toBeInTheDocument();
    expect(darkButton.querySelector(".lucide-moon")).not.toBeInTheDocument();
  });

  it("respects a saved dark choice when it mounts", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");

    render(<ThemeToggle />);

    expect(htmlTheme()).toBe("dark");
    expect(screen.getByRole("button", { name: "Cambiar a tema claro" })).toBeInTheDocument();
  });

  it("goes from a dark system to light on the first click", async () => {
    mockSystemTheme(true);
    const user = userEvent.setup();
    render(<ThemeToggle />);

    expect(htmlTheme()).toBeNull();
    const button = screen.getByRole("button", { name: "Cambiar a tema claro" });
    expect(button.querySelector(".lucide-sun")).toBeInTheDocument();

    await user.click(button);

    expect(htmlTheme()).toBe("light");
    expect(storedTheme()).toBe("light");
    expect(screen.getByRole("button", { name: "Cambiar a tema oscuro" })).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<ThemeToggle />);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("root layout theme script", () => {
  const source = readFileSync(join(process.cwd(), "app/layout.tsx"), "utf8");

  it("applies the saved theme from localStorage before paint", () => {
    expect(source).toMatch(/<head>/);
    expect(source).toContain("localStorage.getItem");
    expect(source).toContain("rgb-theme");
    expect(source).toContain("data-theme");
  });

  it("lets React accept the attribute set by the inline script", () => {
    expect(source).toMatch(/<html[^>]*suppressHydrationWarning/);
  });
});
