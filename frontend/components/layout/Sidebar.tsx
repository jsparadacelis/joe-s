"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NoticeCountBadge } from "@/components/layout/NoticeCountBadge";
import { ReadyCountBadge } from "@/components/layout/ReadyCountBadge";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { NAV_ITEMS } from "@/lib/nav";

export interface SidebarProps {
  id?: string;
  /** Below `md` the sidebar is folded away unless the header's «Menú» opened it. Desktop always shows it. */
  open?: boolean;
}

export function Sidebar({ id, open = false }: SidebarProps) {
  const pathname = usePathname();
  const placement = open ? "fixed inset-y-0 left-0 z-20 flex md:sticky" : "hidden md:sticky md:flex";

  return (
    <aside id={id} className={`${placement} top-0 h-screen w-side flex-none flex-col gap-6 overflow-y-auto bg-side px-4 py-5 text-side-ink`}>
      <div className="px-2.5 text-l font-semibold">
        RGB <span className="font-serif font-normal italic">Proyectos</span>
      </div>
      <nav aria-label="Principal">
        <ul className="flex flex-col gap-0.5">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center gap-2.5 rounded-base px-2.5 py-[9px] text-m outline-focus-on-side hover:bg-side-active ${
                    active ? "bg-side-active font-medium" : ""
                  }`}
                >
                  <Icon aria-hidden="true" size={16} />
                  {label}
                  {href === "/to-promote" ? <ReadyCountBadge /> : null}
                  {href === "/notices" ? <NoticeCountBadge /> : null}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="mt-auto">
        <ThemeToggle />
      </div>
    </aside>
  );
}
