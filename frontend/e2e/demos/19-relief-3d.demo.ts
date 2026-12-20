import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("3D relief: the viewer controls and the answer for a fictitious reference", async ({ page }) => {
  await open(page, "/projects/PRY-2026-005/phase/3");
  const heading = page.getByRole("heading", { name: "Relieve 3D del terreno" });
  await scrollTo(heading);
  await caption(page, "Relieve 3D del terreno: consulta de solo lectura");
  await beat(page, 1500);
  await caption(page, "Controles: recorte, lado de la vista y exageración vertical");
  await page.getByRole("combobox", { name: "Exageración vertical" }).focus();
  await beat(page, 1200);
  await caption(page, "Ver relieve con la referencia de la ficha (ficticia)");
  await page.getByRole("button", { name: "Ver relieve" }).click();
  await expect(page.getByText(/No se encontró la parcela|No se pudo/)).toBeVisible({ timeout: 30_000 });
  await caption(page, "Referencia ficticia: el Catastro no la encuentra y no hay relieve");
  await beat(page, 2500);
});
