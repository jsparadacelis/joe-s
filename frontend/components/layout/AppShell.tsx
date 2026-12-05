"use client";

import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

/** Access screens are shown without the application chrome (sidebar and header). */
const ACCESS_PATHS = new Set(["/login", "/login/mfa"]);

export function AppShell({ children, account }: { children: ReactNode; account?: ReactNode }) {
  const pathname = usePathname() ?? "";
  const bare = ACCESS_PATHS.has(pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname);
  const sidebarId = useId();
  const menuButtonRef = useRef<HTMLButtonElement | null>(null);
  // Below `md` the sidebar is folded away; the header's «Menú» button opens it as a panel.
  const [menuOpen, setMenuOpen] = useState(false);
  const [menuPathname, setMenuPathname] = useState(pathname);
  if (menuPathname !== pathname) {
    // Navigating closes the menu (state reset during render, no effect needed).
    setMenuPathname(pathname);
    setMenuOpen(false);
  }

  useEffect(() => {
    if (!menuOpen) return;
    // The panel comes before «Menú» in the page, so move focus into it; Tab from its last link reaches «Menú» again.
    document.getElementById(sidebarId)?.querySelector<HTMLElement>("a[href]")?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMenuOpen(false);
      menuButtonRef.current?.focus();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [menuOpen, sidebarId]);

  if (bare) {
    return (
      <main id="content" className="flex min-h-screen flex-col px-4 py-6 md:px-7">
        {children}
      </main>
    );
  }

  return (
    <div className="flex min-h-screen">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-10 focus:rounded-base focus:bg-surface focus:px-3 focus:py-2"
      >
        Saltar al contenido
      </a>
      <Sidebar id={sidebarId} open={menuOpen} />
      {menuOpen ? (
        // The open panel covers «Menú»; tapping outside it closes the menu (Escape does it from the keyboard).
        <div aria-hidden="true" className="fixed inset-0 z-10 bg-ink/30 md:hidden" onClick={() => setMenuOpen(false)} />
      ) : null}
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          account={account}
          menuControls={sidebarId}
          menuOpen={menuOpen}
          onMenuToggle={() => setMenuOpen((open) => !open)}
          menuButtonRef={menuButtonRef}
        />
        <main id="content" className="flex min-w-0 flex-col gap-5 px-4 py-6 md:px-7">
          {children}
        </main>
      </div>
    </div>
  );
}
