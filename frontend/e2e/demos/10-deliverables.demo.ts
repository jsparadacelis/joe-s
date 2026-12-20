import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("deliverables: create one, review, approve and issue a version", async ({ page }) => {
  await open(page, "/projects/PRY-2026-005/deliverables");
  await caption(page, "Entregables del proyecto (como líder técnico y firmante)");
  await beat(page, 1500);

  const form = page.getByRole("form", { name: "Nuevo entregable" });
  await scrollTo(form);
  await caption(page, "Nuevo entregable: nombre y enlace a la carpeta oficial");
  await typeSlowly(form.getByRole("textbox", { name: "Nombre" }), "Memoria del anteproyecto");
  await typeSlowly(form.getByRole("textbox", { name: "Enlace a la carpeta oficial" }), "https://example.com/carpeta/anteproyecto");
  await form.getByRole("button", { name: "Crear entregable" }).click();
  const table = page.getByRole("table", { name: "Entregables del proyecto" });
  await expect(table).toContainText("Memoria del anteproyecto");
  await scrollTo(table);
  await beat(page, 1200);

  await caption(page, "Abrir el detalle: estado documental y acciones");
  await table.getByRole("button", { name: "Memoria del anteproyecto" }).click();
  const detail = page.getByRole("region", { name: "Detalle del entregable" });
  await expect(detail).toBeVisible();
  await scrollTo(detail);
  await beat(page, 1200);

  const actions = detail.getByRole("group", { name: "Acciones del entregable" });
  await caption(page, "Enviar a revisión");
  await actions.getByRole("button", { name: "Enviar a revisión" }).click();
  await expect(detail).toContainText("En revisión");
  await beat(page, 1000);
  await caption(page, "Aprobar (líder técnico)");
  await actions.getByRole("button", { name: "Aprobar" }).click();
  await expect(detail).toContainText("Aprobado");
  await beat(page, 1000);
  await caption(page, "Emitir la versión (firmante habilitado)");
  await actions.getByRole("button", { name: "Emitir" }).click();
  const confirm = detail.getByRole("group", { name: "Confirmar emisión" });
  await expect(confirm).toBeVisible();
  await beat(page, 1200);
  await confirm.getByRole("button", { name: "Confirmar emisión" }).click();
  await expect(detail).toContainText("Emitido");
  await scrollTo(detail);
  await caption(page, "Versión emitida: el contenido queda congelado");
  await beat(page, 2500);
});
