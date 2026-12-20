import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo, typeSlowly } from "./helpers";

test("plan and timing: consumption per phase, next milestone, pause and resume", async ({ page }) => {
  await open(page, "/projects/PRY-2026-008/phase/6");
  await page.getByRole("navigation", { name: "Secciones del proyecto" }).getByRole("link", { name: "Plan y tiempos" }).click();
  await expect(page.getByText("PRY-2026-008 · Plan y tiempos")).toBeVisible();
  await caption(page, "Plan y tiempos: semanas activas frente al plan");
  await beat(page, 1800);
  await scrollTo(page.getByRole("table", { name: /Plan, semanas activas/ }));
  await caption(page, "Consumo por fase con semáforo");
  await beat(page, 1800);

  await scrollTo(page.getByRole("heading", { name: "Próximo hito" }));
  await caption(page, "Editar el próximo hito");
  await page.getByRole("button", { name: "Editar próximo hito" }).click();
  const milestone = page.getByRole("form", { name: "Editar próximo hito" });
  await milestone.getByLabel("Nombre").fill("");
  await typeSlowly(milestone.getByLabel("Nombre"), "Visita de obra con la propiedad");
  await milestone.getByLabel("Fecha").fill("2026-12-23");
  await milestone.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByText("Visita de obra con la propiedad")).toBeVisible();
  await beat(page, 1500);

  await scrollTo(page.getByRole("heading", { name: "Pausa del proyecto" }));
  await caption(page, "Pausar el proyecto: motivo y reanudación prevista");
  await page.getByRole("button", { name: "Pausar proyecto" }).click();
  const pause = page.getByRole("form", { name: "Pausar proyecto" });
  await pause.getByLabel("Motivo").selectOption({ label: "Espera de organismo" });
  await pause.getByLabel("Fecha prevista de reanudación").fill("2027-01-15");
  await beat(page);
  await pause.getByRole("button", { name: "Guardar pausa" }).click();
  await expect(page.getByRole("heading", { name: "Pausa activa" })).toBeVisible();
  await scrollTo(page.getByRole("heading", { name: "Pausa activa" }));
  await caption(page, "Reloj parado: las semanas activas no avanzan");
  await beat(page, 2000);

  await caption(page, "Reanudar cuando llega la respuesta");
  await page.getByRole("button", { name: "Reanudar" }).click();
  await beat(page);
  await page.getByRole("button", { name: "Confirmar reanudación" }).click();
  await expect(page.getByRole("button", { name: "Pausar proyecto" })).toBeVisible();
  await scrollTo(page.getByRole("table", { name: "Historial de pausas del proyecto" }));
  await caption(page, "La pausa queda en el historial");
  await beat(page, 2200);
});
