import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

/**
 * RGB-40: «Tareas y semana» against the real API and Postgres. It uses the seeded phase 3 project
 * (`PRY-2026-005`) and a unique title per run, so it can run again on the same database. It never
 * tests withdrawal or miss causes (both depend on the weekday) and asserts the week heading without
 * depending on the current day: commitments are made for «esta semana», always offered on a pending task.
 */
const API = (process.env.E2E_API_URL ?? "http://127.0.0.1:8146").replace(/\/+$/, "");
const PROJECT = "PRY-2026-005";
const PARTNER = { user_id: "e2e-partner", role: "partner", qualifications: ["sponsor"] };
const READER = { user_id: "e2e-administration", role: "administration", qualifications: [] };

async function actAs(request: APIRequestContext, identity: typeof PARTNER): Promise<void> {
  const answer = await request.post(`${API}/__e2e__/identity`, { data: identity });
  expect(answer.ok()).toBe(true);
}

const card = (page: Page, title: string) => page.getByRole("article", { name: `Tarea: ${title}` });
const column = (page: Page, name: string) => page.getByRole("region", { name });

const openMore = (page: Page, title: string) =>
  card(page, title).getByRole("button", { name: `Más acciones de la tarea «${title}»` }).click();

async function createTask(page: Page, title: string): Promise<void> {
  await page.getByRole("button", { name: "Nueva tarea", exact: true }).click();
  const form = page.getByRole("form", { name: "Nueva tarea" });
  await form.getByLabel("Título").fill(title);
  await form.getByRole("button", { name: "Crear tarea" }).click();
  await expect(card(page, title)).toBeVisible();
  await expect(form).toHaveCount(0);
}

async function startTask(page: Page, title: string): Promise<void> {
  await card(page, title).getByRole("button", { name: `Empezar la tarea «${title}»` }).click();
  await expect(column(page, "En curso").getByRole("article", { name: `Tarea: ${title}` })).toBeVisible();
}

async function setWipLimit(page: Page, limit: string): Promise<void> {
  const inProgress = column(page, "En curso");
  await inProgress.getByRole("button", { name: "Cambiar límite" }).click();
  const form = inProgress.getByRole("form", { name: "Editar límite de trabajo en curso" });
  await form.getByLabel("Límite de trabajo en curso").fill(limit);
  await form.getByRole("button", { name: "Guardar límite" }).click();
  await expect(page.getByText("Límite de trabajo en curso actualizado")).toBeVisible();
  await expect(form).toHaveCount(0);
  await expect(inProgress.getByText(new RegExp(`^\\d+ / ${limit}$`))).toBeVisible();
}

test.afterEach(async ({ request }) => {
  await actAs(request, PARTNER);
});

test("tasks board: create, commit, start, finish, discard, exceed the WIP limit and read-only role", async ({
  page,
  request,
}) => {
  test.setTimeout(180_000);
  page.setDefaultTimeout(15_000);
  await page.setViewportSize({ width: 1440, height: 1400 });
  const stamp = Date.now();
  const finishedTitle = `Tarea E2E terminada ${stamp} (ejemplo)`;
  const discardedTitle = `Tarea E2E descartada ${stamp} (ejemplo)`;
  const wipOneTitle = `Tarea E2E en curso 1 ${stamp} (ejemplo)`;
  const wipTwoTitle = `Tarea E2E en curso 2 ${stamp} (ejemplo)`;

  await actAs(request, PARTNER);
  await page.goto(`/projects/${PROJECT}/tasks`);
  await expect(page.getByRole("heading", { level: 2, name: /^Semana del / })).toBeVisible();
  await expect(page.getByLabel("Fase")).toHaveValue("3");
  await expect(column(page, "Por hacer")).toBeVisible();
  await expect(column(page, "En curso")).toBeVisible();
  await expect(column(page, "Hecho esta semana")).toBeVisible();

  await test.step("crear, comprometer para esta semana, empezar y terminar", async () => {
    await createTask(page, finishedTitle);
    const article = card(page, finishedTitle);
    await openMore(page, finishedTitle);
    await article.getByRole("button", { name: `Comprometer para esta semana la tarea «${finishedTitle}»` }).click();
    await expect(page.getByText("Tarea comprometida")).toBeVisible();
    await expect(article.getByText("comprometida", { exact: true })).toBeVisible();

    await startTask(page, finishedTitle);
    await expect(page.getByText("Tarea movida a En curso")).toBeVisible();
    await card(page, finishedTitle).getByRole("button", { name: `Marcar como hecha la tarea «${finishedTitle}»` }).click();
    await expect(page.getByText("Tarea marcada como hecha")).toBeVisible();
    await expect(
      column(page, "Hecho esta semana").getByRole("article", { name: `Tarea: ${finishedTitle}` }),
    ).toBeVisible();
  });

  await test.step("descartar con motivo obligatorio", async () => {
    await createTask(page, discardedTitle);
    await openMore(page, discardedTitle);
    await card(page, discardedTitle).getByRole("button", { name: `Descartar la tarea «${discardedTitle}»` }).click();
    const form = page.getByRole("form", { name: `Descartar tarea «${discardedTitle}»` });
    await form.getByRole("button", { name: "Confirmar descarte" }).click();
    await expect(form.getByText("El motivo es obligatorio.")).toBeVisible();
    await form.getByLabel("Motivo del descarte").fill("Duplicada en la prueba (ejemplo).");
    await form.getByRole("button", { name: "Confirmar descarte" }).click();
    await expect(page.getByText("Tarea descartada")).toBeVisible();
    await expect(card(page, discardedTitle)).toHaveCount(0);
  });

  await test.step("superar el límite de trabajo en curso avisa sin bloquear", async () => {
    await setWipLimit(page, "1");
    await createTask(page, wipOneTitle);
    await createTask(page, wipTwoTitle);
    await startTask(page, wipOneTitle);
    await startTask(page, wipTwoTitle);
    const inProgress = column(page, "En curso");
    await expect(inProgress.getByText("Por encima del límite de trabajo en curso")).toBeVisible();
    await expect(inProgress.getByText(/^\d+ \/ 1$/)).toBeVisible();

    // The warning does not block moving tasks: return both to «Por hacer» and restore the demo limit.
    for (const title of [wipOneTitle, wipTwoTitle]) {
      await openMore(page, title);
      await card(page, title).getByRole("button", { name: `Volver a por hacer la tarea «${title}»` }).click();
      await expect(column(page, "Por hacer").getByRole("article", { name: `Tarea: ${title}` })).toBeVisible();
    }
    await setWipLimit(page, "4");
  });

  await test.step("un rol sin permiso ve el tablero en solo lectura y la API rechaza la escritura", async () => {
    await actAs(request, READER);
    await page.reload();
    await expect(page.getByRole("heading", { level: 2, name: /^Semana del / })).toBeVisible();
    await expect(page.getByRole("button", { name: "Nueva tarea" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Cambiar límite" })).toHaveCount(0);
    await expect(card(page, wipOneTitle).getByRole("button")).toHaveCount(0);
    await expect(page.getByRole("form")).toHaveCount(0);

    const refused = await request.post(`${API}/api/projects/${PROJECT}/tasks`, {
      data: { title: `No permitida ${stamp} (ejemplo)` },
    });
    expect(refused.status()).toBe(403);
    expect(((await refused.json()) as { detail: { code: string } }).detail.code).toBe("forbidden");
  });
});
