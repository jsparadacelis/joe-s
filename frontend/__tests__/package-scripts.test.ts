/**
 * @jest-environment node
 *
 * RGB-7 · `npm run seed` leaves the app in a reproducible demo state: the script must exist
 * and delegate to scripts/seed-demo.sh (local-only seeding with its own production guard).
 * RGB-59 · the guard must run before the migrations, so a refused target never touches the database.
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

describe("scripts/seed-demo.sh", () => {
  const script = readFileSync(resolve(frontendDir, "../scripts/seed-demo.sh"), "utf8");

  it("checks the target before applying migrations", () => {
    const check = script.indexOf("shared.seed_demo --check-only");
    const migrate = script.indexOf("shared.migrate");

    expect(check).toBeGreaterThan(-1);
    expect(migrate).toBeGreaterThan(-1);
    expect(check).toBeLessThan(migrate);
  });
});
