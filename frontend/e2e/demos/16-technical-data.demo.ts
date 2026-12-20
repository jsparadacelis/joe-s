import { expect, test } from "@playwright/test";
import { beat, caption, open, scrollTo } from "./helpers";

test("technical data: alerts, editing a datum, verification and capacity", async ({ page }) => {
  await open(page, "/projects/PRY-2026-004/phase/2");
  const heading = page.getByRole("heading", { name: "Datos técnicos del inmueble" });
  await scrollTo(heading);
  await caption(page, "Datos técnicos del inmueble (como directora de proyecto)");
  await beat(page, 1500);
  await scrollTo(page.getByRole("region", { name: "Alertas de los datos" }));
  await caption(page, "Alertas calculadas a partir de los datos");
  await beat(page, 2000);

  await caption(page, "Todos los datos son editables y conservan su origen");
  const zone = page.getByRole("combobox", { name: "Zona climática" });
  await scrollTo(zone);
  await zone.selectOption("D2");
  await beat(page);
  const verified = page.getByRole("checkbox", { name: "Verificado Zona climática" });
  await expect(verified).toBeEnabled();
  await verified.click();
  await expect(verified).toBeChecked();
  await beat(page, 1200);

  await caption(page, "Planeamiento: cambia la edificabilidad");
  const buildability = page.getByRole("textbox", { name: "Edificabilidad" });
  await scrollTo(buildability);
  await buildability.fill("0,8");
  await buildability.press("Tab");
  await beat(page, 1200);
  await scrollTo(page.getByRole("heading", { name: "Capacidad" }));
  await caption(page, "La capacidad se recalcula sola");
  await expect(page.getByText("336 m²t · limita: Edificabilidad")).toBeVisible();
  await beat(page, 2200);
});
