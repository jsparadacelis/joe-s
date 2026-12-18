"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { canCallApi } from "@/lib/auth-token";

export interface NavCountBadgeProps {
  /** Loads the number to show. Keep it stable (`useCallback`): a new function reloads the count. */
  loadCount: () => Promise<number>;
  /** Accessible name for a given count, e.g. «2 avisos pendientes». */
  label: (count: number) => string;
}

/**
 * Count next to a sidebar entry. Reloads on every route change; hidden for 0, while loading, when the
 * API cannot be called and on any failure (the sidebar never breaks because of it).
 */
export function NavCountBadge({ loadCount, label }: NavCountBadgeProps) {
  const pathname = usePathname();
  const [count, setCount] = useState(0);

  useEffect(() => {
    // Each run owns its flag: a navigation or unmount makes an older response stale.
    let stale = false;
    (async () => {
      try {
        if (!(await canCallApi())) throw new Error("no access");
        const loaded = await loadCount();
        if (!stale) setCount(loaded);
      } catch {
        if (!stale) setCount(0);
      }
    })();
    return () => {
      stale = true;
    };
  }, [loadCount, pathname]);

  if (count <= 0) return null;
  return (
    <span
      role="img"
      aria-label={label(count)}
      className="ml-auto min-w-5 rounded-full bg-side-ink px-1.5 py-px text-center text-xs font-medium tabular-nums text-side"
    >
      {count}
    </span>
  );
}
