import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("scoring: rate the seven criteria and keep the history", async ({ page }) => {
  await open(page, "/projects/PRY-2026-002/phase/0");
  await caption(page, "Oportunidad en fase 0: puntuarla");
  await beat(page);
  await page.getByRole("link", { name: "Puntuar oportunidad" }).click();
  await expect(page.getByRole("form", { name: "Puntuar oportunidad" })).toBeVisible();
  await beat(page);

  const form = page.getByRole("form", { name: "Puntuar oportunidad" });
  await caption(page, "Siete criterios de 1 a 5: la nota se calcula al momento");
  const ratings: [string, string][] = [
    ["Encaje del cliente", "4"],
    ["Localización", "3"],
    ["Tipología", "4"],
    ["Presupuesto", "5"],
    ["Plazo", "3"],
    ["Fuente", "4"],
    ["Probabilidad", "4"],
  ];
  for (const [criterion, value] of ratings) {
    await form.getByRole("combobox", { name: criterion }).selectOption(value);
  }
  await scrollTo(form.getByRole("button", { name: "Guardar puntuación" }));
  await beat(page, 1500);

  await caption(page, "Guardar: nueva versión en el historial");
  await form.getByRole("button", { name: "Guardar puntuación" }).click();
  const history = page.getByRole("table", { name: "Historial de puntuaciones" });
  await expect(history.getByRole("cell", { name: "v2" })).toBeVisible();
  await scrollTo(history);
  await beat(page, 2200);
});
