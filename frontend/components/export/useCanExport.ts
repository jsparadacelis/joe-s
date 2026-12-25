"use client";

import { useEffect, useState } from "react";
import { request } from "@/lib/api";
import { canExport, fetchMe, type Me } from "@/lib/me";

// Module-level so the default stays the same function across renders (no refetch loop).
const defaultMeFetcher = () => fetchMe({ request });

/** Whether to show the export buttons: false while the role loads or if it cannot be read (fail closed). */
export function useCanExport(meFetcher: () => Promise<Me> = defaultMeFetcher): boolean {
  const [allowed, setAllowed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    meFetcher().then(
      (me) => {
        if (!cancelled) setAllowed(canExport(me.role));
      },
      () => {
        if (!cancelled) setAllowed(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [meFetcher]);

  return allowed;
}
