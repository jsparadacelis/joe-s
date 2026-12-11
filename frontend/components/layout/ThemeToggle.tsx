"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";
import { isTheme, nextTheme, resolveTheme, THEME_STORAGE_KEY, type Theme } from "@/lib/theme";

const THEME_CHANGE_EVENT = "rgb-theme-change";

function systemPrefersDark(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function storedTheme(): Theme | null {
  if (typeof window === "undefined") return null;
  try {
    const value = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isTheme(value) ? value : null;
  } catch {
    return null;
  }
}

/** `data-theme` when it is already set, then the saved choice, then the system. */
function visibleTheme(): Theme {
  const attribute = document.documentElement.getAttribute("data-theme");
  return resolveTheme(isTheme(attribute) ? attribute : storedTheme(), systemPrefersDark());
}

function subscribeToTheme(onChange: () => void): () => void {
  const media = typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  window.addEventListener("storage", onChange);
  window.addEventListener(THEME_CHANGE_EVENT, onChange);
  media?.addEventListener("change", onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(THEME_CHANGE_EVENT, onChange);
    media?.removeEventListener("change", onChange);
  };
}

/** The server cannot know the choice: the inline script in the root layout applies it before paint. */
function serverTheme(): Theme {
  return "light";
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribeToTheme, visibleTheme, serverTheme);

  useEffect(() => {
    // Restores the attribute that React clears on the development Strict Mode remount.
    const stored = storedTheme();
    if (stored) document.documentElement.setAttribute("data-theme", stored);
  }, []);

  function toggle() {
    const next = nextTheme(visibleTheme());
    document.documentElement.setAttribute("data-theme", next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Private mode may reject writes; the choice still applies for this visit.
    }
    // Same-window localStorage writes do not fire «storage»: tell the component itself.
    window.dispatchEvent(new Event(THEME_CHANGE_EVENT));
  }

  const dark = theme === "dark";
  const Icon = dark ? Sun : Moon;
  const label = dark ? "Cambiar a tema claro" : "Cambiar a tema oscuro";

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      className="flex w-full items-center gap-2.5 rounded-base px-2.5 py-[9px] text-m text-side-ink outline-focus-on-side hover:bg-side-active"
    >
      <Icon aria-hidden="true" size={16} />
      <span aria-hidden="true">{dark ? "Tema claro" : "Tema oscuro"}</span>
    </button>
  );
}
