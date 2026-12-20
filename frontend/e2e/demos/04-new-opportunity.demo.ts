import { expect, test } from "@playwright/test";
import { beat, caption, open, typeSlowly } from "./helpers";

test("new opportunity: fill the form and find it in the portfolio", async ({ page }) => {
  await open(page, "/portfolio");
  await caption(page, "Alta de una oportunidad (datos ficticios)");
  await page.getByRole("link", { name: "Nueva oportunidad" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Nueva oportunidad" })).toBeVisible();
  await beat(page);

  const form = page.getByRole("form", { name: "Nueva oportunidad" });
  await typeSlowly(form.getByRole("textbox", { name: "Nombre" }), "Casa patio Las Encinas (demo)");
  await typeSlowly(form.getByRole("textbox", { name: "Cliente" }), "Familia Ejemplo Este");
  await typeSlowly(form.getByRole("textbox", { name: "Localización" }), "Villa Ejemplo (Provincia Ejemplo)");
  await form.getByRole("combobox", { name: "Tipología" }).selectOption({ label: "Vivienda unifamiliar" });
  await typeSlowly(form.getByRole("textbox", { name: "Responsable" }), "Carla Prueba");
  await typeSlowly(form.getByRole("textbox", { name: "Presupuesto estimado (€)" }), "450000");
  await typeSlowly(form.getByRole("textbox", { name: "Fuente" }), "Recomendación (ficticia)");
  await beat(page);

  await caption(page, "Guardar: entra en fase 0, sin plan hasta promover");
  await form.getByRole("button", { name: "Guardar oportunidad" }).click();
  await page.waitForURL((url) => !url.pathname.endsWith("/opportunities/new"));
  await beat(page, 1500);
  await open(page, "/portfolio");
  await caption(page, "La nueva oportunidad ya está en la cartera");
  const row = page.getByRole("row").filter({ hasText: "Casa patio Las Encinas (demo)" });
  await expect(row).toBeVisible();
  await row.scrollIntoViewIfNeeded();
  await row.hover();
  await beat(page, 2200);
});
