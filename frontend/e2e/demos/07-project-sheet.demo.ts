import { expect, type Page, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

/** Opens a block of the sheet, fills its fields and saves it. */
async function fillBlock(page: Page, block: string, values: [string, string][]): Promise<void> {
  const region = page.getByRole("region", { name: block, exact: true });
  await scrollTo(region);
  await region.getByRole("button", { name: `Editar ${block}` }).click();
  for (const [label, value] of values) {
    const field = region.getByLabel(label, { exact: true });
    if ((await field.getAttribute("type")) === "date") await field.fill(value);
    else await typeSlowly(field, value, 15);
  }
  await region.getByRole("button", { name: "Guardar", exact: true }).click();
  await expect(region.getByRole("button", { name: `Editar ${block}` })).toBeVisible();
  await beat(page, 500);
}

test("project sheet: complete the phase 1 sheet and promote to Briefing", async ({ page }) => {
  await open(page, "/projects/PRY-2026-003/phase/1");
  await caption(page, "Fase 1 · Inicio: ficha del proyecto al 45 %");
  await expect(page.getByRole("navigation", { name: "Fases del proyecto" })).toBeVisible();
  await beat(page, 1500);
  const promotion = page.getByRole("region", { name: "Promoción a Briefing" });
  await scrollTo(promotion);
  await caption(page, "La ficha dice qué falta para poder promover");
  await beat(page, 1500);

  await caption(page, "Rellenar los bloques de la ficha (datos ficticios)");
  await fillBlock(page, "Identificación", [["Referencia catastral", "FICT0001DEMO0001ZZZZ"]]);
  await fillBlock(page, "Encargo", [
    ["Alcance incluido", "Proyecto básico y de ejecución, dirección de obra"],
    ["Alcance excluido", "Interiorismo y paisajismo"],
    ["Fecha de firma del contrato", "2026-12-01"],
  ]);
  await fillBlock(page, "Gobierno", [
    ["Promotor", "Asociación Molino Ejemplo"],
    ["Dirección del proyecto", "Carla Prueba"],
    ["Responsable técnico", "Daniel Simulado"],
  ]);
  await fillBlock(page, "Cliente", [["Contacto del cliente", "contacto@example.com"]]);
  await fillBlock(page, "Riesgo", [
    ["Riesgo principal", "Estado de la estructura de madera"],
    ["Responsable del riesgo", "Daniel Simulado"],
  ]);
  await fillBlock(page, "Información", [["Ruta del repositorio", "https://example.com/proyectos/PRY-2026-003"]]);

  await scrollTo(promotion);
  await caption(page, "Ficha completa: ya se puede promover");
  await expect(promotion).toContainText("100 %");
  await beat(page, 1500);
  await promotion.getByRole("button", { name: "Promover a 2 · Briefing y concepto" }).click();
  const confirm = page.getByRole("button", { name: "Confirmar promoción" });
  if (await confirm.isVisible().catch(() => false)) {
    await caption(page, "Confirmar: la ficha se congela como versión 1");
    await beat(page, 1200);
    await confirm.click();
  }
  await expect(page.getByText("La ficha v1 quedó congelada")).toBeVisible({ timeout: 15_000 });
  await caption(page, "Ficha v1 congelada: el proyecto pasa a Briefing");
  await beat(page, 1800);
  await page.getByRole("link", { name: "Ir a Briefing y concepto" }).or(page.getByRole("button", { name: "Ir a Briefing y concepto" })).click();
  await expect(page.getByText("PRY-2026-003 · Fase 2: Briefing y concepto")).toBeVisible();
  await caption(page, "Proyecto en fase 2 · Briefing y concepto");
  await beat(page, 2500);
});
