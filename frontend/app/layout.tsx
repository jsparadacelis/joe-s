import type { Metadata } from "next";
import { JetBrains_Mono, Manrope, Newsreader } from "next/font/google";
import type { ReactNode } from "react";
import { AccountMenu } from "@/components/auth/AccountMenu";
import { AppShell } from "@/components/layout/AppShell";
import { getAuthMode } from "@/lib/auth";
import "@/lib/supabase/server-token";
import "./globals.css";

const manrope = Manrope({ subsets: ["latin"], variable: "--font-manrope", display: "swap" });
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains-mono", display: "swap" });
const newsreader = Newsreader({
  subsets: ["latin"],
  style: "italic",
  variable: "--font-newsreader",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "RGB Proyectos", template: "%s · RGB Proyectos" },
  description: "Gestión de proyectos de RGB Arquitectos por fases-estado.",
};

// Runs while the browser parses <head>, before the first paint, so a saved theme
// never flashes the system one. Keep the key in sync with `THEME_STORAGE_KEY`.
const themeScript = `(function(){try{var t=localStorage.getItem("rgb-theme");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}})()`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es" className={`${manrope.variable} ${jetbrainsMono.variable} ${newsreader.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <AppShell account={getAuthMode() === "supabase" ? <AccountMenu /> : undefined}>{children}</AppShell>
      </body>
    </html>
  );
}
