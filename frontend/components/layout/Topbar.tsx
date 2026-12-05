"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { InviteButton } from "@/components/layout/InviteButton";
import { request } from "@/lib/api";
import { canInvite, fetchMe, type Me } from "@/lib/me";
import { findNavItem } from "@/lib/nav";

// Module-level so the default stays the same function across renders (no refetch loop).
const defaultMeFetcher = () => fetchMe({ request });

export interface TopbarProps {
  account?: ReactNode;
  meFetcher?: () => Promise<Me>;
}

export function Topbar({ account, meFetcher = defaultMeFetcher }: TopbarProps) {
  const pathname = usePathname();
  const current = findNavItem(pathname);
  // Null while loading or if the fetch fails: the invite button stays hidden.
  const [role, setRole] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    meFetcher().then(
      (me) => {
        if (!cancelled) setRole(me.role);
      },
      () => {
        if (!cancelled) setRole(null);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [meFetcher]);

  return (
    <header className="sticky top-0 z-5 flex items-center justify-between gap-4 border-b border-hair bg-bg px-7 py-3.5">
      <nav aria-label="Migas de pan">
        <ol className="flex items-center gap-2 text-s text-muted">
          <li>RGB Proyectos</li>
          {current ? (
            <li className="flex items-center gap-2">
              <span aria-hidden="true">/</span>
              <span aria-current="page" className="font-medium text-ink">
                {current.label}
              </span>
            </li>
          ) : null}
        </ol>
      </nav>
      <div className="flex items-center gap-3">
        {canInvite(role) ? <InviteButton /> : null}
        {account}
      </div>
    </header>
  );
}
