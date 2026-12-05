/**
 * @jest-environment node
 *
 * RGB-7 · `npm run seed` leaves the app in a reproducible demo state: the script must exist
 * and delegate to scripts/seed-demo.sh (local-only seeding with its own production guard).
 */
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

const frontendDir = join(__dirname, "..");
const packageJson = JSON.parse(readFileSync(join(frontendDir, "package.json"), "utf8")) as {
  scripts: Record<string, string>;
};

describe("package.json scripts", () => {
  it("defines a seed script that runs scripts/seed-demo.sh", () => {
    expect(packageJson.scripts.seed).toBe("bash ../scripts/seed-demo.sh");
  });

  it("points the seed script at an existing file", () => {
    const target = (packageJson.scripts.seed ?? "").replace(/^bash /, "");
    expect(target).toMatch(/scripts\/seed-demo\.sh$/);
    expect(existsSync(resolve(frontendDir, target))).toBe(true);
  });

  it("follows the same style as the dev script", () => {
    expect(packageJson.scripts.dev).toBe("bash ../scripts/dev.sh");
  });
});
