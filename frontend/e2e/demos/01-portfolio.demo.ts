import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("portfolio: summary, filters and the way into a project", async ({ page }) => {
  await open(page, "/portfolio");
  await caption(page, "Cartera: resumen y semáforo de cada proyecto");
  await expect(page.getByRole("table", { name: "Proyectos de la cartera" })).toBeVisible();
  await beat(page, 1500);

  await caption(page, "Filtrar por semáforo: plan superado");
  await page.getByRole("combobox", { name: "Semáforo" }).selectOption({ label: "Plan superado" });
  await expect(page.getByRole("status").filter({ hasText: "Mostrando" })).not.toContainText("8 de 8");
  await beat(page, 1500);

  await caption(page, "Filtrar por responsable");
  await page.getByRole("combobox", { name: "Semáforo" }).selectOption({ label: "Todos" });
  await page.getByRole("combobox", { name: "Responsable" }).selectOption({ label: "Carla Prueba" });
  await beat(page, 1500);
  await page.getByRole("combobox", { name: "Responsable" }).selectOption({ label: "Todos" });
  await scrollTo(page.getByRole("table", { name: "Proyectos de la cartera" }));
  await beat(page);

  await caption(page, "Abrir un proyecto desde la cartera");
  await page.getByRole("link", { name: /PRY-2026-005/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Centro de día Ribera/ })).toBeVisible();
  await caption(page, "Ficha del proyecto en su fase actual");
  await beat(page, 1800);
});
