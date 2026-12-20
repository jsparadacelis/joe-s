import { expect, test } from "@playwright/test";
import { beat, caption, open } from "./helpers";

test("notices: overdue pauses and the jump to the project's timing", async ({ page }) => {
  await open(page, "/portfolio");
  await caption(page, "La barra lateral cuenta los avisos pendientes");
  await beat(page, 1200);
  await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: /Avisos/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Avisos" })).toBeVisible();
  await caption(page, "Avisos: pausas que superaron su reanudación prevista");
  await expect(page.getByRole("table", { name: "Avisos pendientes" })).toBeVisible();
  await beat(page, 2000);

  await caption(page, "Del aviso al plan y tiempos del proyecto");
  await page.getByRole("link", { name: /PRY-2026-006/ }).click();
  await expect(page.getByRole("heading", { name: "Pausa activa" })).toBeVisible();
  await page.getByRole("heading", { name: "Pausa activa" }).scrollIntoViewIfNeeded();
  await beat(page, 2000);
});
