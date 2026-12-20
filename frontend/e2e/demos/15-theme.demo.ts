import { expect, test } from "@playwright/test";
import { beat, caption, open } from "./helpers";

test("theme: switch between light and dark from the sidebar", async ({ page }) => {
  await open(page, "/portfolio");
  await caption(page, "Tema claro");
  await beat(page, 1500);
  await page.getByRole("button", { name: "Cambiar a tema oscuro" }).click();
  await caption(page, "Tema oscuro, con un clic en la barra lateral");
  await expect(page.getByRole("button", { name: "Cambiar a tema claro" })).toBeVisible();
  await beat(page, 1500);
  await page.getByRole("navigation", { name: "Principal" }).getByRole("link", { name: "Proyectos", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Proyectos" })).toBeVisible();
  await caption(page, "El tema se mantiene al navegar");
  await beat(page, 1500);
  await page.getByRole("link", { name: /PRY-2026-004/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Edificio de 12 viviendas/ })).toBeVisible();
  await beat(page, 1500);
  await page.getByRole("button", { name: "Cambiar a tema claro" }).click();
  await caption(page, "Y de vuelta al tema claro");
  await beat(page, 1500);
});
