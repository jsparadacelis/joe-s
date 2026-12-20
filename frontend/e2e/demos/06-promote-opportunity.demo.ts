import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("promotion: proposed plan and promotion of an opportunity to Inicio", async ({ page }) => {
  await open(page, "/projects/PRY-2026-001/scoring");
  await caption(page, "Oportunidad puntuada: toca decidir");
  await beat(page);

  const scale = page.getByRole("group", { name: "Escala" });
  await scrollTo(scale);
  await caption(page, "Elegir la escala: plan propuesto de semanas por fase");
  await scale.getByRole("radio", { name: "Media" }).check();
  await beat(page, 1800);

  const promote = page.getByRole("button", { name: "Promover a 1 · Inicio" });
  await scrollTo(promote);
  await caption(page, "Promover es una decisión de la persona (socio o director)");
  await beat(page);
  await promote.click();
  await caption(page, "Confirmar: el scoring y el plan quedan congelados");
  await beat(page, 1500);
  await page.getByRole("button", { name: "Confirmar promoción" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Proyecto promovido a 1 · Inicio" })).toBeVisible();
  await caption(page, "Promovido: se congela la versión 1 del scoring y el plan");
  await beat(page, 2000);
  await page.getByRole("link", { name: "Ir a Inicio" }).click();
  await expect(page.getByText("PRY-2026-001 · Fase 1: Inicio")).toBeVisible();
  await caption(page, "Proyecto en fase 1 · Inicio, con el plan confirmado");
  await beat(page, 2500);
});
