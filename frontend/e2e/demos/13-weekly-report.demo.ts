import { expect, test } from "@playwright/test";
import { beat, caption, open } from "./helpers";

test("weekly report: the screen as it stands today", async ({ page }) => {
  await open(page, "/portfolio");
  await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Reporte semanal" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Reporte semanal" })).toBeVisible();
  await caption(page, "Reporte semanal: aún sin datos (pantalla preparada)");
  await beat(page, 3000);
});
