"use client";

import { useCallback } from "react";
import { NavCountBadge } from "@/components/layout/NavCountBadge";
import { fetchToPromote, type ToPromote } from "@/lib/to-promote";

export interface ReadyCountBadgeProps {
  fetcher?: () => Promise<ToPromote>;
}

const defaultFetcher = () => fetchToPromote();
const label = (count: number) => `${count} ${count === 1 ? "proyecto listo" : "proyectos listos"} para promover`;

/** Number of projects ready to promote, next to «Por promover». Hidden for 0, while loading and on any failure. */
export function ReadyCountBadge({ fetcher = defaultFetcher }: ReadyCountBadgeProps) {
  const loadCount = useCallback(async () => (await fetcher()).readyCount, [fetcher]);
  return <NavCountBadge loadCount={loadCount} label={label} />;
}
