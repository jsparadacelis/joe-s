import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("risks, issues and decisions of a project", async ({ page }) => {
  await open(page, "/projects/PRY-2026-005/risks");
  await caption(page, "Riesgos, incidencias y decisiones del proyecto");
  await beat(page, 1500);

  const form = page.getByRole("form", { name: "Nuevo riesgo o incidencia" });
  await scrollTo(form);
  await caption(page, "Registrar un riesgo con impacto y propietario");
  await form.getByRole("combobox", { name: "Impacto" }).selectOption({ label: "Alto" });
  await typeSlowly(form.getByRole("textbox", { name: "Descripción" }), "Retraso en el informe de accesibilidad");
  await form.getByRole("combobox", { name: "Propietario" }).selectOption({ label: "director.proyecto@example.com" });
  await form.getByLabel("Fecha de revisión").fill("2027-01-10");
  await typeSlowly(form.getByLabel("Respuesta"), "Pedir el informe con antelación");
  await form.getByRole("button", { name: "Registrar" }).click();
  const table = page.getByRole("table", { name: "Riesgos e incidencias del proyecto" });
  await expect(table).toContainText("Retraso en el informe de accesibilidad");
  await scrollTo(table);
  await beat(page, 1500);

  const alerts = page.getByRole("list", { name: "Alertas activas de la ficha" });
  await scrollTo(alerts);
  await caption(page, "Las alertas de los datos técnicos solo proponen riesgos");
  await beat(page, 1200);
  await alerts.getByRole("button", { name: "Proponer riesgo" }).last().click();
  await beat(page, 1500);
  await expect(table).toContainText(/pendiente|12 %/i);
  await scrollTo(table);
  await caption(page, "Riesgo propuesto: una persona lo acepta o lo descarta");
  await beat(page, 1800);

  const decision = page.getByRole("form", { name: "Nueva decisión" });
  await scrollTo(decision);
  await caption(page, "Registrar una decisión: qué, quién y cuándo");
  await typeSlowly(decision.getByRole("textbox", { name: "Qué se decidió" }), "Mantener la estructura de hormigón");
  await typeSlowly(decision.getByRole("textbox", { name: "Quién decidió" }), "El cliente");
  await decision.getByRole("button", { name: "Registrar decisión" }).click();
  const decisions = page.getByRole("table", { name: "Decisiones del proyecto" });
  await expect(decisions).toContainText("Mantener la estructura de hormigón");
  await scrollTo(decisions);
  await beat(page, 2200);
});
