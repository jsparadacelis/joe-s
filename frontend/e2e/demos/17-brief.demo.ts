import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("brief: complete the brief, record the client's approval and promote", async ({ page }) => {
  await open(page, "/projects/PRY-2026-004/phase/2");
  const brief = page.getByRole("form", { name: "Brief" });
  await scrollTo(page.getByRole("heading", { name: "Brief", exact: true }));
  await caption(page, "Brief de la fase 2 (como directora de proyecto)");
  await beat(page, 1500);

  await scrollTo(brief);
  await caption(page, "Completar el brief: topográfico, alineación y aprobación");
  await typeSlowly(brief.getByLabel("Levantamiento topográfico"), "Encargado a topografía (ficticio)", 20);
  await typeSlowly(brief.getByLabel("Alineación"), "Alineación oficial a la calle Muestra", 20);
  await brief.getByLabel("Aprobación del cliente").selectOption({ label: "En reunión" });
  await beat(page);
  await brief.getByRole("button", { name: "Guardar brief" }).click();
  await beat(page, 1200);

  const promotion = page.getByRole("region", { name: "Promoción a Anteproyecto" });
  await scrollTo(promotion);
  await caption(page, "Los siete requisitos se cumplen");
  await beat(page, 1500);
  await promotion.getByRole("button", { name: "Promover a 3 · Anteproyecto" }).click();
  await page.getByRole("button", { name: "Confirmar promoción" }).click();
  await expect(promotion.getByText("El proyecto está en pausa")).toBeVisible();
  await caption(page, "El proyecto está en pausa: no se puede promover");
  await beat(page, 2000);

  await caption(page, "Reanudar la pausa en Plan y tiempos");
  const tabs = page.getByRole("navigation", { name: "Secciones del proyecto" });
  await tabs.getByRole("link", { name: "Plan y tiempos" }).click();
  await scrollTo(page.getByRole("heading", { name: "Pausa activa" }));
  await page.getByRole("button", { name: "Reanudar" }).click();
  await page.getByRole("button", { name: "Confirmar reanudación" }).click();
  await expect(page.getByRole("button", { name: "Pausar proyecto" })).toBeVisible();
  await beat(page, 1200);

  await tabs.getByRole("link", { name: "Fase y promoción" }).click();
  const again = page.getByRole("region", { name: "Promoción a Anteproyecto" });
  await scrollTo(again);
  await caption(page, "Ahora sí: promover a Anteproyecto");
  await again.getByRole("button", { name: "Promover a 3 · Anteproyecto" }).click();
  await beat(page, 800);
  await page.getByRole("button", { name: "Confirmar promoción" }).click();
  await expect(page.getByText(/Brief v1 congelado/).first()).toBeVisible({ timeout: 15_000 });
  await caption(page, "Brief congelado como v1 y proyecto en fase 3");
  await beat(page, 2500);
});
