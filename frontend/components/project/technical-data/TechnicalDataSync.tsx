"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

const noop = () => {};
// Two contexts: the editor only needs the (stable) notifier, so a new version does not repaint it.
const ChangedContext = createContext<() => void>(noop);
const VersionContext = createContext(0);

/**
 * Lets the technical data editor tell its neighbours (the brief of phase 2) that the sheet changed on the server, so
 * they can fetch what depends on it without a page reload. The page is a server component: it cannot hand a callback
 * from one client component to another, so both read this context.
 */
export function TechnicalDataSync({ children }: { children: ReactNode }) {
  const [version, setVersion] = useState(0);
  const changed = useCallback(() => setVersion((n) => n + 1), []);
  return (
    <ChangedContext.Provider value={changed}>
      <VersionContext.Provider value={version}>{children}</VersionContext.Provider>
    </ChangedContext.Provider>
  );
}

/** Call after the server accepted a change to the technical data; a no-op outside `TechnicalDataSync`. */
export function useTechnicalDataChanged(): () => void {
  return useContext(ChangedContext);
}

/** Grows by one with every change; `0` until the first one (and always outside `TechnicalDataSync`). */
export function useTechnicalDataVersion(): number {
  return useContext(VersionContext);
}
