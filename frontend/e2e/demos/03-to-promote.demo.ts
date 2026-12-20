import { expect, test } from "@playwright/test";
import { beat, caption, open } from "./helpers";

test("to promote: projects whose exit deliverable is ready", async ({ page }) => {
  await open(page, "/portfolio");
  await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: /Por promover/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Por promover" })).toBeVisible();
  await caption(page, "Por promover: entregable de salida y quién promueve");
  await expect(page.getByRole("table", { name: "Proyectos por promover" })).toBeVisible();
  await beat(page, 2200);
  await page.mouse.wheel(0, 400);
  await caption(page, "Lo que falta para promover, proyecto a proyecto");
  await beat(page, 1800);
  await page.mouse.wheel(0, -400);

  await caption(page, "Abrir una oportunidad lista para promover");
  await page.getByRole("link", { name: /PRY-2026-001/ }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: /Los Almendros/ })).toBeVisible();
  await beat(page, 1800);
});
