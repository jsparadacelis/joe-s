import { defineConfig, devices } from "@playwright/test";

const onCi = Boolean(process.env.CI);
const stagingUrl = process.env.STAGING_URL?.replace(/\/+$/, "");

/**
 * `npm run test:staging` runs the smoke test against STAGING_URL. `npm run test:e2e` runs the
 * local portfolio test against the API and web app started by CI on http://127.0.0.1:3000.
 * Install the browser once with `npx playwright install chromium`.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: onCi,
  retries: onCi ? 1 : 0,
  workers: 1,
  reporter: onCi
    ? [["github"], ["html", { outputFolder: "playwright-report", open: "never" }]]
    : "list",
  use: {
    baseURL: process.env.PLAYWRIGHT_TEST_BASE_URL ?? stagingUrl ?? "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
