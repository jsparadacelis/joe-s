"use client";

import { useCallback } from "react";
import { NavCountBadge } from "@/components/layout/NavCountBadge";
import { fetchNotices, type Notices } from "@/lib/notices";

export interface NoticeCountBadgeProps {
  fetcher?: () => Promise<Notices>;
}

const defaultFetcher = () => fetchNotices();
const label = (count: number) => `${count} ${count === 1 ? "aviso pendiente" : "avisos pendientes"}`;

/** Number of pending notices (RGB-21), next to «Avisos». Hidden for 0, while loading and on any failure. */
export function NoticeCountBadge({ fetcher = defaultFetcher }: NoticeCountBadgeProps) {
  const loadCount = useCallback(async () => (await fetcher()).count, [fetcher]);
  return <NavCountBadge loadCount={loadCount} label={label} />;
}
