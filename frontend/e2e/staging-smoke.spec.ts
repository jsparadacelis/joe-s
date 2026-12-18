import { expect, test } from "@playwright/test";

/**
 * Staging smoke test: open a fictitious opportunity, go through its phase and promote it.
 *
 * It mutates the staging database (the demo project moves from phase 0 to 1). Run
 * `bash scripts/staging/reset-data.sh` before a fresh run. The API must be in dev mode with the
 * demo partner as its fixed context (see docs/staging.md); the partner may start an opportunity.
 */
const STAGING_URL = process.env.STAGING_URL?.replace(/\/+$/, "");

test.describe("staging smoke", () => {
  test.skip(!STAGING_URL, "Define STAGING_URL (por ejemplo https://joe-s-staging.vercel.app).");

  test("navega una fase y promueve un proyecto ficticio", async ({ page }) => {
    await page.goto("/projects");
    await expect(page.getByRole("heading", { name: "Proyectos", level: 1 })).toBeVisible();

    // The demo seed creates this opportunity in phase 0 and scores it above the threshold.
    const projectName = "Vivienda unifamiliar Los Almendros (demo)";
    const opportunity = page.getByRole("link", { name: /Vivienda unifamiliar Los Almendros/ });
    await expect(opportunity).toBeVisible();
    await opportunity.click();

    await expect(page).toHaveURL(/\/projects\/[^/]+\/phase\/0$/);
    await expect(page.getByRole("heading", { name: projectName, level: 1 })).toBeVisible();
    await page.getByRole("link", { name: "Puntuar oportunidad" }).click();

    await expect(page.getByRole("radio", { name: "Media" })).toBeVisible();
    await page.getByRole("radio", { name: "Media" }).check();

    const promote = page.getByRole("button", { name: "Promover a 1 · Inicio" });
    await expect(promote).toBeEnabled();
    await promote.click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();

    await expect(page.getByText(/Proyecto promovido a 1 · Inicio/)).toBeVisible();
    await page.getByRole("link", { name: "Ir a Inicio" }).click();
    await expect(page).toHaveURL(/\/phase\/1$/);
    await expect(page.getByRole("heading", { name: projectName, level: 1 })).toBeVisible();
    await expect(page.getByText(/Fase 1: Inicio/).first()).toBeVisible();
  });
});
