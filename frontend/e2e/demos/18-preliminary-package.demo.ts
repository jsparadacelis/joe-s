import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("preliminary package: fill the four points and promote to Proyecto básico", async ({ page }) => {
  await open(page, "/projects/PRY-2026-005/phase/3");
  await caption(page, "Fase 3 · Anteproyecto (como directora de proyecto)");
  await beat(page, 1200);
  const form = page.getByRole("form", { name: "Paquete de anteproyecto" });
  await scrollTo(form);
  await caption(page, "Paquete de anteproyecto: cuatro puntos obligatorios");
  await typeSlowly(form.getByLabel("Alternativas estudiadas"), "Planta en L con patio", 20);
  await form.getByLabel("Alternativas estudiadas").press("Enter");
  await form.getByLabel("Alternativas estudiadas").pressSequentially("Dos volúmenes unidos por pasarela", { delay: 20 });
  await typeSlowly(form.getByLabel("Coste objetivo"), "1250000.00", 20);
  await typeSlowly(form.getByLabel("Materialidad e imágenes"), "https://example.com/carpeta/materialidad", 15);
  await form.getByLabel("Aprobación del cliente").fill("2026-12-15");
  await beat(page);
  await form.getByRole("button", { name: "Guardar paquete" }).click();

  const promotion = page.getByRole("region", { name: "Promoción a Proyecto básico" });
  await expect(promotion.getByRole("button", { name: "Promover a 4 · Proyecto básico" })).toBeEnabled();
  await scrollTo(promotion);
  await caption(page, "Requisitos cumplidos: promover a Proyecto básico");
  await beat(page, 1500);
  await promotion.getByRole("button", { name: "Promover a 4 · Proyecto básico" }).click();
  await beat(page, 1000);
  await page.getByRole("button", { name: "Confirmar promoción" }).click();
  await expect(page.getByText(/Fase 4|congelado/).first()).toBeVisible({ timeout: 15_000 });
  await caption(page, "Paquete congelado y proyecto en fase 4");
  await beat(page, 2500);
});
