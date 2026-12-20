import { defineConfig, devices } from "@playwright/test";

/**
 * `npm run demos` records one video per finished feature against a LOCAL stack seeded with
 * fictitious demo data (`seed_demo`), never against staging or production.
 * `scripts/demo-gifs.sh` starts the stack, runs this config and turns the videos into GIFs.
 * The normal `npm run test:e2e` never picks these files up: they end in `.demo.ts`.
 */
const size = { width: 1280, height: 800 };

export default defineConfig({
  testDir: "./e2e/demos",
  testMatch: "*.demo.ts",
  outputDir: "./demo-results",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  reporter: "list",
  use: {
    baseURL: process.env.DEMO_BASE_URL ?? "http://127.0.0.1:3010",
    ...devices["Desktop Chrome"],
    viewport: size,
    video: { mode: "on", size },
    colorScheme: "light",
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    launchOptions: { slowMo: Number(process.env.DEMO_SLOW_MO ?? 350) },
  },
  projects: [{ name: "demos" }],
});
