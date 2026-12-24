import { readFile } from "node:fs/promises";
import { expect, type APIRequestContext, type Page, test } from "@playwright/test";

/**
 * RGB-44: the export buttons download real files from the local API (fictitious demo study). The files stay in
 * Playwright's temporary folder and are never kept.
 */

const API = (process.env.E2E_API_URL ?? "http://127.0.0.1:8146").replace(/\/+$/, "");

async function actAs(request: APIRequestContext, role: string): Promise<void> {
  const qualifications = role === "partner" ? ["sponsor"] : [];
  const answer = await request.post(`${API}/__e2e__/identity`, { data: { user_id: `e2e-${role}`, role, qualifications } });
  expect(answer.ok()).toBe(true);
}

async function downloadWith(page: Page, button: string): Promise<{ name: string; content: Buffer }> {
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: button }).click()]);
  const content = await readFile(await download.path());
  await expect(page.getByText(`Descarga lista: ${download.suggestedFilename()}`)).toBeAttached();
  await expect(page.getByRole("button", { name: button })).toBeEnabled();
  return { name: download.suggestedFilename(), content };
}

/** Code of the seeded demo project with this number (`PRY-<year>-<number>`). */
async function demoCode(request: APIRequestContext, number: string): Promise<string> {
  const { projects } = (await (await request.get(`${API}/api/portfolio`)).json()) as { projects: { code: string }[] };
  const project = projects.find(({ code }) => new RegExp(`^PRY-\\d{4}-${number}$`).test(code));
  expect(project).toBeDefined();
  return project!.code;
}

/** With `E2E_SCREENSHOTS=<dir>` the run saves pictures in both themes (fictitious data), for the PR. */
async function shot(page: Page, name: string): Promise<void> {
  const dir = process.env.E2E_SCREENSHOTS;
  if (!dir) return;
  await page.screenshot({ path: `${dir}/${name}-light.png` });
  await page.getByRole("button", { name: "Cambiar a tema oscuro" }).click();
  await page.screenshot({ path: `${dir}/${name}-dark.png` });
  await page.getByRole("button", { name: "Cambiar a tema claro" }).click();
}

test.beforeEach(async ({ page, request }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await actAs(request, "partner");
});
// Leave the API as the default person for the specs that run after this one.
test.afterEach(async ({ request }) => actAs(request, "partner"));

test("a partner downloads the study as JSON and as a zip of CSVs", async ({ page }) => {
  await page.goto("/settings");
  const panel = page.getByRole("region", { name: "Exportar datos del estudio" });
  await panel.scrollIntoViewIfNeeded();
  await shot(page, "settings-export");

  const json = await downloadWith(page, "Descargar JSON");
  expect(json.name).toMatch(/^rgb-study-\d{4}-\d{2}-\d{2}\.json$/);
  const study = JSON.parse(json.content.toString("utf8")) as { format_version: unknown; projects: unknown[] };
  expect(study.format_version).toBeDefined();
  expect(study.projects.length).toBeGreaterThan(0);

  const zip = await downloadWith(page, "Descargar CSV (zip)");
  expect(zip.name).toMatch(/^rgb-study-\d{4}-\d{2}-\d{2}\.zip$/);
  // A local file header at the start, the end-of-directory record at the end and the expected entries.
  expect(zip.content.subarray(0, 4).toString("latin1")).toBe("PK\x03\x04");
  expect(zip.content.subarray(-22, -18).toString("latin1")).toBe("PK\x05\x06");
  expect(zip.content.includes("manifest.json")).toBe(true);
  expect(zip.content.includes("projects.csv")).toBe(true);
});

test("a director downloads the sheet of a project as a PDF", async ({ page, request }) => {
  const code = await demoCode(request, "003");
  await actAs(request, "director");
  await page.goto(`/projects/${code}/phase/1`);
  await page.getByRole("button", { name: "Descargar PDF" }).scrollIntoViewIfNeeded();
  await shot(page, "sheet-pdf");
  const pdf = await downloadWith(page, "Descargar PDF");
  expect(pdf.name).toBe(`rgb-sheet-${code}.pdf`);
  expect(pdf.content.subarray(0, 5).toString("latin1")).toBe("%PDF-");
  expect(pdf.content.subarray(-16).toString("latin1")).toContain("%%EOF");
});

test("shows «Preparando…» while the file is on its way", async ({ page }) => {
  let release!: () => void;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/api/export/study.json", async (route) => {
    await released;
    await route.continue();
  });
  await page.goto("/settings");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Descargar JSON" }).click();
  await expect(page.getByRole("button", { name: "Preparando…" })).toBeDisabled();
  await shot(page, "settings-export-preparing");
  release();
  await download;
  await expect(page.getByRole("button", { name: "Descargar JSON" })).toBeEnabled();
});

test("an architect sees no export, and losing the role midway shows the API's 403", async ({ page, request }) => {
  const code = await demoCode(request, "003");
  await page.goto("/settings");
  await expect(page.getByRole("button", { name: "Descargar JSON" })).toBeVisible();
  await actAs(request, "architect");
  const refusal = page.waitForResponse("**/api/export/study.json");
  await page.getByRole("button", { name: "Descargar JSON" }).click();
  const answer = await refusal;
  expect(answer.status()).toBe(403);
  const { message } = ((await answer.json()) as { detail: { message: string } }).detail;
  const alert = page.getByRole("alert").filter({ hasText: "No se pudo descargar el JSON." });
  await expect(alert).toContainText(message);
  await alert.scrollIntoViewIfNeeded();
  await shot(page, "settings-export-forbidden");

  for (const path of ["/settings", `/projects/${code}/phase/1`]) {
    const me = page.waitForResponse("**/api/me");
    await page.goto(path);
    await me;
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("button", { name: /^Descargar/ })).toHaveCount(0);
  }
});

test("an opportunity (phase 0) and a sample project have no PDF", async ({ page, request }) => {
  const opportunity = await demoCode(request, "001");
  for (const path of [`/projects/${opportunity}/phase/0`, `/projects/${opportunity}/phase/1`, "/projects/PRY-EJ-001/phase/1"]) {
    await page.goto(path);
    // The partner's own header button proves the role has been read.
    await expect(page.getByRole("button", { name: "Invitar a alguien" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Descargar PDF" })).toHaveCount(0);
  }
});
