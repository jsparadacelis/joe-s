import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("change requests: register, analyse and record the promoter's decision", async ({ page }) => {
  await open(page, "/projects/PRY-2026-005/change-requests");
  await caption(page, "Registro de cambios (como directora de proyecto)");
  await beat(page, 1500);

  await page.getByRole("button", { name: "Nuevo cambio" }).click();
  const form = page.getByRole("form", { name: "Nuevo cambio" });
  await expect(form).toBeVisible();
  await caption(page, "Nuevo cambio: origen, causa, descripción e impacto");
  await typeSlowly(form.getByLabel("Origen", { exact: true }), "Cliente");
  await typeSlowly(form.getByLabel("Causa", { exact: true }), "Ampliar la sala polivalente");
  await typeSlowly(form.getByLabel("Descripción", { exact: true }), "Unir la sala polivalente con el aula taller");
  await form.getByRole("checkbox", { name: "Alcance" }).check();
  await typeSlowly(form.getByLabel("Descripción del impacto en el alcance"), "Más superficie útil en planta baja");
  await form.getByRole("checkbox", { name: "Plazo" }).check();
  await typeSlowly(form.getByLabel("Descripción del impacto en el plazo"), "Una semana más de anteproyecto");
  await caption(page, "Opciones estudiadas y recomendación");
  await form.getByRole("button", { name: "Añadir opción" }).click();
  await typeSlowly(form.getByLabel("Opción 1", { exact: true }), "Unir ambas salas con un tabique móvil");
  await form.getByRole("button", { name: "Añadir opción" }).click();
  await typeSlowly(form.getByLabel("Opción 2", { exact: true }), "Mantener las salas separadas");
  await typeSlowly(form.getByLabel("Recomendación", { exact: true }), "Tabique móvil: flexible y sin obra mayor");
  await scrollTo(form.getByRole("button", { name: "Registrar cambio" }));
  await beat(page);
  await form.getByRole("button", { name: "Registrar cambio" }).click();
  const table = page.getByRole("table", { name: "Cambios del proyecto" });
  await expect(table).toContainText("Unir la sala polivalente");
  await beat(page, 1200);

  await caption(page, "Abrir el cambio y analizarlo");
  await table.getByText("Unir la sala polivalente").click();
  const detail = page.getByRole("region", { name: "Detalle del cambio" });
  await expect(detail).toBeVisible();
  await scrollTo(detail);
  await detail.getByRole("button", { name: "Analizar" }).click();
  await expect(detail).toContainText("Analizado");
  await beat(page, 1200);

  await caption(page, "Registrar la decisión del promotor");
  await detail.getByRole("button", { name: "Aprobar" }).click();
  await detail.getByLabel("Fecha de la decisión").fill("2026-12-18");
  await detail.getByLabel("Medio de la decisión").selectOption({ label: "Reunión" });
  await beat(page);
  await detail.getByRole("button", { name: /Confirmar/ }).first().click();
  await expect(detail).toContainText("Aprobado");
  await scrollTo(detail);
  await caption(page, "Cambio aprobado, con fecha y medio de la decisión");
  await beat(page, 2500);
});
