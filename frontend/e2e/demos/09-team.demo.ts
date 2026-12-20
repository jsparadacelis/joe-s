import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("team: assign and remove functions in a project", async ({ page }) => {
  await open(page, "/projects/PRY-2026-004/phase/2");
  await page.getByRole("navigation", { name: "Secciones del proyecto" }).getByRole("link", { name: "Equipo" }).click();
  await expect(page.getByRole("table", { name: "Equipo del proyecto" })).toBeVisible();
  await caption(page, "Equipo del proyecto: quién hace qué");
  await beat(page, 1800);

  const assign = page.getByRole("form", { name: "Asignar una función" });
  await scrollTo(assign);
  await caption(page, "Asignar una función a una persona del estudio");
  await assign.getByRole("combobox", { name: "Persona" }).selectOption({ label: "firmante@example.com" });
  await assign.getByRole("combobox", { name: "Función" }).selectOption({ label: "Firmante habilitado" });
  await beat(page);
  await assign.getByRole("button", { name: "Asignar" }).click();
  const row = page.getByRole("row").filter({ hasText: "firmante@example.com" });
  await expect(row).toBeVisible();
  await scrollTo(row);
  await beat(page, 1800);

  await caption(page, "Quitar una función");
  await page.getByRole("button", { name: "Quitar a arquitecta@example.com como Arquitecto" }).click();
  await beat(page);
  await page.getByRole("row").filter({ hasText: "arquitecta@example.com" }).getByRole("button", { name: "Confirmar" }).click();
  await expect(page.getByRole("row").filter({ hasText: "arquitecta@example.com" })).toHaveCount(0);
  await beat(page, 2000);
});
