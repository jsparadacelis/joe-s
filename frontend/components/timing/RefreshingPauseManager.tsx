"use client";

import { useRouter } from "next/navigation";
import { PauseManager, type PauseManagerProps } from "@/components/timing/PauseManager";

export type RefreshingPauseManagerProps = Omit<PauseManagerProps, "showHistory" | "onChanged">;

/**
 * RGB-23 (B): the pause manager inside the real timing of «Plan y tiempos». The page already shows the
 * pause history of the timing (with weeks and the ongoing pause), so this one hides its own, and after
 * pausing or resuming it refreshes the page so the summary («Reloj parado») and that history read the
 * new state of the clock from the server.
 */
export function RefreshingPauseManager(props: RefreshingPauseManagerProps) {
  const router = useRouter();
  return <PauseManager {...props} showHistory={false} onChanged={() => router.refresh()} />;
}
