"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { PhaseId } from "@/lib/phases";

export type ProjectTabsProps = {
  code: string;
  currentPhase: PhaseId;
};

export function ProjectTabs({ code, currentPhase }: ProjectTabsProps) {
  const path = usePathname() ?? "";
  const base = `/projects/${code}`;
  const tabs = [
    { text: "Fase y promoción", href: `${base}/phase/${currentPhase}`, active: path.startsWith(`${base}/phase/`) },
    { text: "Plan y tiempos", href: `${base}/plan-and-timing`, active: path === `${base}/plan-and-timing` },
    { text: "Tareas y semana", href: `${base}/tasks`, active: path === `${base}/tasks` },
    { text: "Equipo", href: `${base}/team`, active: path === `${base}/team` },
    { text: "Entregables", href: `${base}/deliverables`, active: path === `${base}/deliverables` },
    { text: "Cambios", href: `${base}/change-requests`, active: path === `${base}/change-requests` },
    { text: "Riesgos", href: `${base}/risks`, active: path === `${base}/risks` },
    { text: "Trámite municipal", href: `${base}/municipal`, active: path === `${base}/municipal` },
  ];
  return (
    // With more tabs than fit in a narrow window the row scrolls sideways instead of widening the page.
    <nav aria-label="Secciones del proyecto" className="overflow-x-auto">
      <ul className="flex w-max min-w-full gap-1 border-b border-hair">
        {tabs.map(({ text, href, active }) => (
          <li key={href}>
            <Link
              href={href}
              aria-current={active ? "page" : undefined}
              className={`-mb-px block whitespace-nowrap rounded-t-base border-b px-3.5 py-2 text-m font-medium ${
                active ? "border-point bg-surface-2 text-ink" : "border-hair text-muted"
              }`}
            >
              {text}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
