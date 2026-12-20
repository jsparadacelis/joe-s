import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("settings: week templates, scale factors, scoring and the study team", async ({ page }) => {
  await open(page, "/settings");
  await caption(page, "Ajustes: plantillas de semanas por tipología");
  await beat(page, 1200);

  const house = page.getByRole("group", { name: "Vivienda unifamiliar" });
  const briefing = house.getByRole("spinbutton", { name: "Fase 2: Briefing y concepto" });
  await briefing.fill("4");
  await caption(page, "Cambiar una fase recalcula el total");
  await beat(page);
  await house.getByRole("button", { name: "Guardar" }).click();
  await expect(house.getByRole("button", { name: "Guardar" })).toBeDisabled();
  await beat(page, 1200);

  await scrollTo(page.getByRole("heading", { name: "Factores de escala" }));
  await caption(page, "Factores de escala por tamaño");
  await beat(page, 1200);

  const scoring = page.getByRole("form", { name: "Ajustes de scoring" });
  await scrollTo(scoring);
  await caption(page, "Pesos del scoring y umbral de recomendación");
  await scoring.getByRole("spinbutton", { name: "Peso de Probabilidad" }).fill("2");
  await beat(page);
  await scoring.getByRole("button", { name: "Guardar scoring" }).click();
  await expect(scoring.getByRole("button", { name: "Guardar scoring" })).toBeDisabled();
  await beat(page, 1200);

  const invite = page.getByRole("form", { name: "Invitar a una persona" });
  await scrollTo(page.getByRole("table", { name: "Equipo del estudio" }));
  await caption(page, "Equipo del estudio: invitar a una persona");
  await beat(page);
  await scrollTo(invite);
  await typeSlowly(invite.getByRole("textbox", { name: "Correo electrónico" }), "nueva.arquitecta@example.com");
  await invite.getByRole("combobox", { name: "Rol" }).selectOption({ label: "Arquitecto" });
  await beat(page);
  await invite.getByRole("button", { name: "Invitar" }).click();
  await expect(page.getByRole("table", { name: "Equipo del estudio" })).toContainText("nueva.arquitecta@example.com");
  await scrollTo(page.getByRole("row").filter({ hasText: "nueva.arquitecta@example.com" }));
  await beat(page, 2200);
});
