import { expect, test } from "@playwright/test";

test("the portfolio loads fictitious projects from the local API", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1400 });
  await page.goto("/portfolio");

  await expect(page.getByRole("heading", { level: 1, name: "Cartera" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Proyectos de la cartera" })).toBeVisible();

  const projectLink = page.getByRole("link", { name: /PRY-\d{4}-003/ });
  await expect(projectLink).toBeVisible();
  await expect(projectLink).toHaveAttribute("href", /^\/projects\/PRY-\d{4}-003\/phase\/1$/);

  const projectWithoutSheet = page.getByRole("row").filter({ hasText: /PRY-\d{4}-001/ });
  await expect(projectWithoutSheet).toContainText("Sin fecha");
  await page.addStyleTag({ content: "nextjs-portal { display: none !important; }" });
  await page.screenshot({
    path: "../docs/plans/RGB-11/screenshots/portfolio-live-api-sin-fecha.png",
    fullPage: true,
  });
});
