"use client";

import { useEffect, useState, type ReactNode, type Ref } from "react";
import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";
import { InviteButton } from "@/components/layout/InviteButton";
import { request } from "@/lib/api";
import { canInvite, fetchMe, type Me } from "@/lib/me";
import { findNavItem } from "@/lib/nav";

// Module-level so the default stays the same function across renders (no refetch loop).
const defaultMeFetcher = () => fetchMe({ request });

export interface TopbarProps {
  account?: ReactNode;
  /** Id of the folded sidebar. When given, a «Menú» button (small screens only) opens and closes it. */
  menuControls?: string;
  menuOpen?: boolean;
  onMenuToggle?: () => void;
  menuButtonRef?: Ref<HTMLButtonElement>;
  meFetcher?: () => Promise<Me>;
}

export function Topbar({
  account,
  menuControls,
  menuOpen = false,
  onMenuToggle,
  menuButtonRef,
  meFetcher = defaultMeFetcher,
}: TopbarProps) {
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
    <header className="sticky top-0 z-5 flex items-center justify-between gap-2 border-b border-hair bg-bg px-4 py-3.5 md:gap-4 md:px-7">
      {menuControls ? (
        <button
          ref={menuButtonRef}
          type="button"
          aria-expanded={menuOpen}
          aria-controls={menuControls}
          onClick={onMenuToggle}
          className="inline-flex flex-none items-center gap-1.5 rounded-base px-2 py-1.5 text-s text-ink hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-point md:hidden"
        >
          <Menu aria-hidden="true" size={16} />
          Menú
        </button>
      ) : null}
      <nav aria-label="Migas de pan" className="min-w-0 flex-1">
        <ol className="flex flex-wrap items-center gap-x-2 text-s text-muted">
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
      <div className="flex flex-none items-center gap-2 md:gap-3">
        {canInvite(role) ? <InviteButton /> : null}
        {account}
      </div>
    </header>
  );
}
