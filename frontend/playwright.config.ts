import { defineConfig, devices } from "@playwright/test";

/**
 * Smoke test against the staging environment. It does not start a local server: it uses the
 * STAGING_URL (the Vercel domain with the staging branch). Install the browser once with
 * `npx playwright install chromium`.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: process.env.STAGING_URL?.replace(/\/+$/, ""),
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
