import { expect, type APIRequestContext, type Locator, type Page, test } from "@playwright/test";

/**
 * RGB-46: the whole path of a project from Oportunidad (0) to Proyecto básico (4), driven through the real
 * interface against the real API and Postgres. It creates its own opportunity, so it can run again on the same
 * database. The API is the test-only app (`backend/tests/e2e/app.py`): the external services answer with recorded
 * responses and `/__e2e__/identity` switches who the API (and the Next.js server) acts as between steps.
 *
 * Every promotion is first tried by a person without authority (the interface, the API's 403, the unchanged phase and
 * the rejection in `audit_events`) and then done by the person with authority (new phase, frozen version in read-only,
 * audit event).
 */

const API = (process.env.E2E_API_URL ?? "http://127.0.0.1:8146").replace(/\/+$/, "");
// The fictitious cadastral reference the recorded Catastro answers.
const CADASTRAL_REFERENCE = "9872023VH5797S0001WX";

type Identity = { user_id: string; role: string; qualifications: string[] };
const PARTNER: Identity = { user_id: "e2e-partner", role: "partner", qualifications: ["sponsor"] };
const ARCHITECT: Identity = { user_id: "e2e-architect", role: "architect", qualifications: [] };
const PROJECT_DIRECTOR: Identity = { user_id: "e2e-project-director", role: "project_director", qualifications: [] };

type AuditEvent = { user_id: string; entity: string; entity_id: string; action: string; outcome: string; version: number | null };

async function actAs(request: APIRequestContext, identity: Identity): Promise<void> {
  const answer = await request.post(`${API}/__e2e__/identity`, { data: identity });
  expect(answer.ok()).toBe(true);
}

async function auditOf(request: APIRequestContext, code: string): Promise<AuditEvent[]> {
  const answer = await request.get(`${API}/__e2e__/audit`, { params: { entity_id: code } });
  expect(answer.ok()).toBe(true);
  return (await answer.json()) as AuditEvent[];
}

async function phaseOf(request: APIRequestContext, code: string): Promise<number> {
  const answer = await request.get(`${API}/api/projects/${code}`);
  expect(answer.ok()).toBe(true);
  return ((await answer.json()) as { current_phase: number }).current_phase;
}

/** The audit events written since `before` events were known. */
async function newAudit(request: APIRequestContext, code: string, before: number): Promise<AuditEvent[]> {
  return (await auditOf(request, code)).slice(before);
}

/**
 * The shared check of a promotion nobody with authority made: the API answers 403 and the phase does not move, and the
 * rejection is audited as `rejected` under the person's own id.
 */
async function expectRefusedByTheApi(request: APIRequestContext, code: string, path: string, phase: number, action: string, body?: unknown) {
  const before = (await auditOf(request, code)).length;
  const answer = await request.post(`${API}/api/projects/${code}/${path}`, { data: body });
  expect(answer.status()).toBe(403);
  expect(((await answer.json()) as { detail: { code: string } }).detail.code).toBe("no_authority");
  expect(await phaseOf(request, code)).toBe(phase);
  const written = await newAudit(request, code, before);
  expect(written).toHaveLength(1);
  expect(written[0]).toMatchObject({ user_id: ARCHITECT.user_id, outcome: "rejected", entity_id: code, action });
}

/** The audit events a promotion by the person with authority wrote: all `ok`, one of them with the frozen version. */
async function expectPromotionAudited(request: APIRequestContext, code: string, before: number, version: number) {
  const written = await newAudit(request, code, before);
  expect(written.length).toBeGreaterThan(0);
  expect(written.every((event) => event.outcome === "ok" && event.user_id !== ARCHITECT.user_id)).toBe(true);
  expect(written.some((event) => event.version === version)).toBe(true);
}

/** Opens a block of the project sheet, fills its fields and saves it. */
async function fillBlock(page: Page, block: string, values: [string, string][]): Promise<void> {
  const region = page.getByRole("region", { name: block, exact: true });
  await region.getByRole("button", { name: `Editar ${block}` }).click();
  for (const [label, value] of values) await region.getByLabel(label, { exact: true }).fill(value);
  await region.getByRole("button", { name: "Guardar", exact: true }).click();
  await expect(region.getByRole("button", { name: `Editar ${block}` })).toBeVisible();
}

async function openPhase(page: Page, code: string, phase: number): Promise<void> {
  await page.goto(`/projects/${code}/phase/${phase}`);
  await expect(page.getByText(new RegExp(`${code} · Fase ${phase}:`))).toBeVisible();
}

/** A date `days` from today as `YYYY-MM-DD`, so the test does not age. */
function inDays(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date.toISOString().slice(0, 10);
}

/** With `E2E_SCREENSHOTS=<dir>` the run saves pictures of key moments (fictitious data), for the PR. */
async function shot(target: Page | Locator, name: string): Promise<void> {
  const dir = process.env.E2E_SCREENSHOTS;
  if (dir) await target.screenshot({ path: `${dir}/${name}.png` });
}

async function expectNothingLeftTheMachine(request: APIRequestContext): Promise<void> {
  const unmatched = await request.get(`${API}/__e2e__/unmatched`);
  expect(await unmatched.json()).toEqual([]);
}

// Leave the API as the default person for the specs that run after this one.
test.afterEach(async ({ request }) => {
  await actAs(request, PARTNER);
});

test("a project goes from Oportunidad to Proyecto básico, and nobody without authority can promote it", async ({ page, request }) => {
  test.setTimeout(240_000);
  test.slow();
  page.setDefaultTimeout(15_000);
  await page.setViewportSize({ width: 1440, height: 1400 });
  const name = `Casa patio E2E ${Date.now()}`;
  let code = "";

  await test.step("alta de una oportunidad", async () => {
    await actAs(request, PARTNER);
    await page.goto("/opportunities/new");
    const form = page.getByRole("form", { name: "Nueva oportunidad" });
    await form.getByRole("textbox", { name: "Nombre" }).fill(name);
    await form.getByRole("textbox", { name: "Cliente" }).fill("Familia Ejemplo E2E");
    await form.getByRole("textbox", { name: "Localización" }).fill("Villa Ejemplo (Provincia Ejemplo)");
    await form.getByRole("combobox", { name: "Tipología" }).selectOption({ label: "Vivienda unifamiliar" });
    await form.getByRole("textbox", { name: "Responsable" }).fill("Carla Prueba");
    await form.getByRole("textbox", { name: "Presupuesto estimado (€)" }).fill("450000");
    await form.getByRole("textbox", { name: "Fuente" }).fill("Recomendación (ficticia)");
    await form.getByRole("button", { name: "Guardar oportunidad" }).click();
    await page.waitForURL((url) => !url.pathname.endsWith("/opportunities/new"));

    await page.goto("/portfolio");
    const row = page.getByRole("row").filter({ hasText: name });
    await expect(row).toBeVisible();
    await expect(row).toContainText("Sin plan hasta promover");
    const match = (await row.getByRole("link").first().getAttribute("href"))?.match(/PRY-\d{4}-\d{3}/);
    expect(match).not.toBeNull();
    code = match![0];
    expect(await phaseOf(request, code)).toBe(0);
  });

  await test.step("scoring y promoción 0 → 1 (primero sin autoridad)", async () => {
    await page.goto(`/projects/${code}/scoring`);
    const form = page.getByRole("form", { name: "Puntuar oportunidad" });
    const ratings: [string, string][] = [
      ["Encaje del cliente", "4"],
      ["Localización", "3"],
      ["Tipología", "4"],
      ["Presupuesto", "5"],
      ["Plazo", "3"],
      ["Fuente", "4"],
      ["Probabilidad", "4"],
    ];
    for (const [criterion, value] of ratings) await form.getByRole("combobox", { name: criterion }).selectOption(value);
    await form.getByRole("button", { name: "Guardar puntuación" }).click();
    await expect(page.getByRole("table", { name: "Historial de puntuaciones" }).getByRole("cell", { name: "v1" })).toBeVisible();

    // An architect has no authority in phase 0: the screen offers the action and the server refuses it.
    await actAs(request, ARCHITECT);
    await page.goto(`/projects/${code}/scoring`);
    await page.getByRole("group", { name: "Escala" }).getByRole("radio", { name: "Media" }).check();
    await expect(page.getByRole("spinbutton", { name: "Semanas de Inicio" })).toBeVisible();
    await page.getByRole("button", { name: "Promover a 1 · Inicio" }).click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "No tienes autoridad" })).toBeVisible();
    await expectRefusedByTheApi(request, code, "start", 0, "start", { scale: "medium", weeks: [4, 6, 8, 10, 12, 6, 4] });

    // The person with authority takes the same screen on and promotes.
    await actAs(request, PARTNER);
    const before = (await auditOf(request, code)).length;
    await page.reload();
    await page.getByRole("group", { name: "Escala" }).getByRole("radio", { name: "Media" }).check();
    await page.getByRole("button", { name: "Promover a 1 · Inicio" }).click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Proyecto promovido a 1 · Inicio" })).toBeVisible();
    expect(await phaseOf(request, code)).toBe(1);
    await expectPromotionAudited(request, code, before, 1);

    // The scoring and the plan are frozen and readable from phase 0.
    await openPhase(page, code, 0);
    await expect(page.getByText("Sin plan hasta promover")).toHaveCount(0);
  });

  await test.step("ficha de la fase 1 y promoción 1 → 2 (primero sin autoridad)", async () => {
    await openPhase(page, code, 1);
    await fillBlock(page, "Identificación", [["Referencia catastral", CADASTRAL_REFERENCE]]);
    await fillBlock(page, "Encargo", [
      ["Alcance incluido", "Proyecto básico y de ejecución, dirección de obra"],
      ["Alcance excluido", "Interiorismo y paisajismo"],
      ["Fecha de firma del contrato", "2026-12-01"],
    ]);
    await fillBlock(page, "Gobierno", [
      ["Promotor", "Asociación Molino Ejemplo"],
      ["Dirección del proyecto", "Carla Prueba"],
      ["Responsable técnico", "Daniel Simulado"],
    ]);
    await fillBlock(page, "Cliente", [["Contacto del cliente", "contacto@example.com"]]);
    await fillBlock(page, "Riesgo", [
      ["Riesgo principal", "Estado de la estructura de madera"],
      ["Responsable del riesgo", "Daniel Simulado"],
    ]);
    await fillBlock(page, "Información", [["Ruta del repositorio", `https://example.com/proyectos/${code}`]]);
    // The next milestone belongs to the project's timing, not to a sheet block.
    await page.goto(`/projects/${code}/plan-and-timing`);
    await page.getByRole("button", { name: "Editar próximo hito" }).click();
    const milestone = page.getByRole("form", { name: "Editar próximo hito" });
    await milestone.getByLabel("Nombre").fill("Reunión de arranque con la propiedad");
    await milestone.getByLabel("Fecha").fill(inDays(14));
    await milestone.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByText("Reunión de arranque con la propiedad")).toBeVisible();
    await openPhase(page, code, 1);
    const promotion = page.getByRole("region", { name: "Promoción a Briefing" });
    await expect(promotion).toContainText("100 %");

    await actAs(request, ARCHITECT);
    await page.reload();
    const refused = page.getByRole("region", { name: "Promoción a Briefing" });
    await expect(refused.getByRole("button", { name: "Promover a 2 · Briefing y concepto" })).toBeDisabled();
    await expect(refused).toContainText("Solo un socio o un director puede promover");
    await expectRefusedByTheApi(request, code, "sheet/promote", 1, "promote");

    await actAs(request, PARTNER);
    const before = (await auditOf(request, code)).length;
    await page.reload();
    const allowed = page.getByRole("region", { name: "Promoción a Briefing" });
    await allowed.getByRole("button", { name: "Promover a 2 · Briefing y concepto" }).click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();
    await expect(page.getByText("La ficha v1 quedó congelada")).toBeVisible();
    expect(await phaseOf(request, code)).toBe(2);
    await expectPromotionAudited(request, code, before, 1);

    await openPhase(page, code, 1);
    await expect(page.getByText("Ficha v1 congelada · solo lectura")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Editar / })).toHaveCount(0);
  });

  await test.step("datos técnicos de la fase 2 con los servicios simulados", async () => {
    await actAs(request, PROJECT_DIRECTOR);
    await openPhase(page, code, 2);
    const panel = page.getByRole("region", { name: "Datos técnicos del inmueble" }).or(page.locator("section", { has: page.getByRole("heading", { name: "Datos técnicos del inmueble" }) }));
    await page.getByRole("button", { name: "Obtener datos técnicos" }).click();
    await expect(page.getByRole("button", { name: "Volver a consultar" })).toBeVisible();
    // Values that only the recorded responses carry.
    await expect(page.getByRole("textbox", { name: "Municipio" })).toHaveValue(/MUNICIPIO DE EJEMPLO/);
    await expect(page.getByRole("textbox", { name: "Producción fotovoltaica" })).toHaveValue("1618");
    await expect(panel.getByText("No se pudo consultar")).toHaveCount(0);
    await expectNothingLeftTheMachine(request);

    // Editing a datum marks it «Editado»; restoring brings the original back.
    const field = page.getByRole("combobox", { name: "Clase" });
    const original = await field.inputValue(); // «Urbano», from the recorded Catastro
    const other = (await field.locator("option").evaluateAll((options) => options.map((o) => (o as HTMLOptionElement).value))).find(
      (value) => value !== "" && value !== original,
    );
    expect(other).toBeTruthy();
    await field.selectOption(other!);
    await expect(page.getByText("Editado", { exact: true })).toHaveCount(1);
    await page.getByRole("button", { name: "Restaurar Clase" }).click();
    await expect(page.getByRole("button", { name: "Restaurar Clase" })).toHaveCount(0);
    await expect(field).toHaveValue(original);
    await expect(page.getByText("Editado", { exact: true })).toHaveCount(0);

    // A datum can be verified by a person.
    const verified = page.getByRole("checkbox", { name: "Verificado Clase" });
    await verified.click();
    await expect(verified).toBeChecked();
    await page.reload();
    await expect(page.getByRole("checkbox", { name: "Verificado Clase" })).toBeChecked();
    await expect(page.getByRole("button", { name: "Volver a consultar" })).toBeVisible();
  });

  await test.step("brief y promoción 2 → 3 (primero sin autoridad)", async () => {
    const brief = page.getByRole("form", { name: "Brief" });
    await brief.getByLabel("Necesidades").fill("Vivienda para una familia de cuatro personas");
    await brief.getByLabel("Programa").fill("Estar-cocina, tres dormitorios y patio");
    await brief.getByLabel("Condicionantes").fill("Parcela con pendiente y retranqueos");
    await brief.getByLabel("Presupuesto objetivo").fill("450000");
    await brief.getByLabel("Plazo").fill(inDays(365));
    await brief.getByLabel("Levantamiento topográfico").fill("Encargado a topografía (ficticio)");
    await brief.getByLabel("Alineación").fill("Alineación oficial a la calle Muestra");
    await brief.getByLabel("Aprobación del cliente").selectOption({ label: "En reunión" });
    await brief.getByRole("button", { name: "Guardar brief" }).click();
    const promotion = page.getByRole("region", { name: "Promoción a Anteproyecto" });
    await expect(promotion.getByRole("button", { name: "Promover a 3 · Anteproyecto" })).toBeEnabled();

    await actAs(request, ARCHITECT);
    await page.reload();
    const refused = page.getByRole("region", { name: "Promoción a Anteproyecto" });
    await expect(refused.getByRole("button", { name: "Promover a 3 · Anteproyecto" })).toBeDisabled();
    await expect(refused).toContainText("Solo el director de proyecto de este proyecto puede promover");
    await shot(refused, "01-brief-promotion-refused-for-architect");
    await expectRefusedByTheApi(request, code, "brief/promote", 2, "promote");

    await actAs(request, PROJECT_DIRECTOR);
    const before = (await auditOf(request, code)).length;
    await page.reload();
    const allowed = page.getByRole("region", { name: "Promoción a Anteproyecto" });
    await allowed.getByRole("button", { name: "Promover a 3 · Anteproyecto" }).click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();
    await expect(page.getByText(/El brief v1 quedó congelado/)).toBeVisible();
    expect(await phaseOf(request, code)).toBe(3);
    await expectPromotionAudited(request, code, before, 1);

    await openPhase(page, code, 2);
    await expect(page.getByText("Brief v1 congelado · solo lectura")).toBeVisible();
    await expect(page.getByRole("button", { name: "Guardar brief" })).toHaveCount(0);
  });

  await test.step("relieve 3D en la fase 3 (antes de promover a 4)", async () => {
    await openPhase(page, code, 3);
    const panel = page.locator("section", { has: page.getByRole("heading", { name: "Relieve 3D del terreno" }) });
    await expect(panel.getByRole("textbox", { name: "Referencia catastral" })).toHaveValue(CADASTRAL_REFERENCE);
    await panel.getByRole("combobox", { name: "Lado máximo de la vista" }).selectOption("300");
    await panel.getByRole("button", { name: "Ver relieve" }).click();
    // The readings come from the recorded plot and elevation model.
    await expect(panel.getByText("Superficie del polígono")).toBeVisible();
    await expect(panel.getByText("Altitud en la parcela").or(panel.getByText("Altitud en la parte visible"))).toBeVisible();
    // Chromium without a GPU may have no WebGL: then the screen says so; it never shows an error.
    const canvas = panel.getByRole("img", { name: /Relieve 3D del terreno de/ });
    const noWebgl = panel.getByText("Este navegador no puede mostrar el modelo 3D (WebGL no disponible).");
    await expect(canvas.or(noWebgl)).toBeVisible();
    test.info().annotations.push({ type: "relief", description: (await noWebgl.isVisible()) ? "no WebGL: notice shown" : "WebGL canvas drawn" });
    await expect(panel.getByText(/No se pudo|No se encontró/)).toHaveCount(0);
    await shot(panel, "02-relief-3d-panel");
    await expectNothingLeftTheMachine(request);
  });

  await test.step("pausa y reanudación en la fase 3", async () => {
    await page.goto(`/projects/${code}/plan-and-timing`);
    await page.getByRole("button", { name: "Pausar proyecto" }).click();
    const pause = page.getByRole("form", { name: "Pausar proyecto" });
    await pause.getByLabel("Motivo").selectOption({ label: "Espera de organismo" });
    await pause.getByLabel("Fecha prevista de reanudación").fill(inDays(30));
    await pause.getByRole("button", { name: "Guardar pausa" }).click();
    await expect(page.getByRole("heading", { name: "Pausa activa" })).toBeVisible();
    await expect(page.getByText("Reloj parado").first()).toBeVisible();
    await shot(page, "03-paused-clock-stopped");

    await page.getByRole("button", { name: "Reanudar" }).click();
    await page.getByRole("button", { name: "Confirmar reanudación" }).click();
    await expect(page.getByRole("button", { name: "Pausar proyecto" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Pausa activa" })).toHaveCount(0);
    await expect(page.getByRole("table", { name: "Historial de pausas del proyecto" })).toContainText("Espera de organismo");
  });

  await test.step("paquete de anteproyecto y promoción 3 → 4 (primero sin autoridad)", async () => {
    await openPhase(page, code, 3);
    const form = page.getByRole("form", { name: "Paquete de anteproyecto" });
    const alternatives = form.getByLabel("Alternativas estudiadas");
    await alternatives.fill("Planta en L con patio\nDos volúmenes unidos por pasarela");
    await form.getByLabel("Coste objetivo").fill("1250000.00");
    await form.getByLabel("Materialidad e imágenes").fill("https://example.com/carpeta/materialidad");
    await form.getByLabel("Aprobación del cliente").fill("2026-12-15");
    await form.getByRole("button", { name: "Guardar paquete" }).click();
    const promotion = page.getByRole("region", { name: "Promoción a Proyecto básico" });
    await expect(promotion.getByRole("button", { name: "Promover a 4 · Proyecto básico" })).toBeEnabled();

    await actAs(request, ARCHITECT);
    await page.reload();
    const refused = page.getByRole("region", { name: "Promoción a Proyecto básico" });
    await expect(refused.getByRole("button", { name: "Promover a 4 · Proyecto básico" })).toBeDisabled();
    await expect(refused).toContainText("Solo el director de proyecto de este proyecto puede promover");
    await expectRefusedByTheApi(request, code, "preliminary-package/promote", 3, "promote");

    await actAs(request, PROJECT_DIRECTOR);
    const before = (await auditOf(request, code)).length;
    await page.reload();
    const allowed = page.getByRole("region", { name: "Promoción a Proyecto básico" });
    await allowed.getByRole("button", { name: "Promover a 4 · Proyecto básico" }).click();
    await page.getByRole("button", { name: "Confirmar promoción" }).click();
    await expect(page.getByText(/El paquete de anteproyecto v1 quedó congelado/)).toBeVisible();
    expect(await phaseOf(request, code)).toBe(4);
    await expectPromotionAudited(request, code, before, 1);

    await openPhase(page, code, 3);
    await expect(page.getByText("Paquete de anteproyecto v1 congelado · solo lectura")).toBeVisible();
    await expect(page.getByRole("button", { name: "Guardar paquete" })).toHaveCount(0);
  });

  await test.step("la cartera lo muestra en Proyecto básico y nada salió a Internet", async () => {
    await page.goto("/portfolio");
    const row = page.getByRole("row").filter({ hasText: name });
    await expect(row).toBeVisible();
    await expect(row).toContainText("Proyecto básico");
    await shot(row, "04-portfolio-row-in-proyecto-basico");
    await expectNothingLeftTheMachine(request);
  });
});
