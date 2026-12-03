/**
 * @jest-environment node
 *
 * RGB-58 · `proxy.ts` and the second factor switch (NEXT_PUBLIC_MFA_REQUIRED), with Supabase simulated.
 */
import { createServerClient } from "@supabase/ssr";
import { NextRequest } from "next/server";
import { MFA_HINT_COOKIE } from "@/lib/auth";
import { proxy } from "@/proxy";

jest.mock("@supabase/ssr", () => ({ createServerClient: jest.fn() }));

const createServerClientMock = createServerClient as unknown as jest.Mock;
const originalEnv = { ...process.env };
const ORIGIN = "https://app.example.test";

type Level = "aal1" | "aal2";
type Cookies = { setAll: (cookies: { name: string; value: string; options: object }[], headers: Record<string, string>) => void };
type Visit = { signedIn?: boolean; aal?: Level; nextLevel?: Level; hint?: boolean; refreshed?: boolean };

async function visit(path: string, { signedIn = true, aal = "aal1", nextLevel = "aal1", hint = false, refreshed = false }: Visit = {}) {
  createServerClientMock.mockImplementation((_url: string, _key: string, { cookies }: { cookies: Cookies }) => ({
    auth: {
      getClaims: async () => {
        if (refreshed) cookies.setAll([{ name: "sb-example", value: "refreshed", options: { path: "/" } }], {});
        return { data: signedIn ? { claims: { aal } } : null, error: null };
      },
      mfa: { getAuthenticatorAssuranceLevel: async () => ({ data: { currentLevel: aal, nextLevel }, error: null }) },
    },
  }));
  const headers: Record<string, string> = hint ? { cookie: `${MFA_HINT_COOKIE}=1` } : {};
  return proxy(new NextRequest(`${ORIGIN}${path}`, { headers }));
}

function expectAllowed(response: Response) {
  expect(response.status).toBe(200);
  expect(response.headers.get("location")).toBeNull();
}

function expectRedirect(response: Response, path: string) {
  expect(response.status).toBe(307);
  expect(response.headers.get("location")).toBe(`${ORIGIN}${path}`);
}

beforeEach(() => {
  process.env.NEXT_PUBLIC_AUTH_MODE = "supabase";
  process.env.NEXT_PUBLIC_SUPABASE_URL = "https://project.example.test";
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = "publishable-key-example";
  delete process.env.NEXT_PUBLIC_MFA_REQUIRED;
});

afterEach(() => {
  process.env = { ...originalEnv };
});

describe("proxy · second factor switched off", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_MFA_REQUIRED = "false";
  });

  it.each<[string, Visit]>([
    ["nothing pending", {}],
    ["the hint cookie left over", { hint: true }],
    ["an enrolled factor", { nextLevel: "aal2" }],
    ["an enrolled factor and the hint cookie", { nextLevel: "aal2", hint: true }],
  ])("lets a session with %s in and sends /login/mfa and /login to the app", async (_name, state) => {
    expectAllowed(await visit("/portfolio", state));
    expectRedirect(await visit("/login/mfa", state), "/");
    expectRedirect(await visit("/login", state), "/");
  });

  it.each(["/portfolio", "/login/mfa"])("still sends %s to /login without session, even with the hint cookie", async (path) => {
    expectRedirect(await visit(path, { signedIn: false, hint: true }), "/login");
  });

  it("keeps the refreshed session cookies", async () => {
    const allowed = await visit("/portfolio", { refreshed: true, nextLevel: "aal2" });
    expect(allowed.cookies.get("sb-example")?.value).toBe("refreshed");
    const redirected = await visit("/login/mfa", { refreshed: true, nextLevel: "aal2" });
    expect(redirected.cookies.get("sb-example")?.value).toBe("refreshed");
  });
});

describe.each([undefined, "true"])("proxy · second factor switched on (variable: %p)", (value) => {
  beforeEach(() => {
    if (value !== undefined) process.env.NEXT_PUBLIC_MFA_REQUIRED = value;
  });

  it.each<[string, Visit]>([
    ["the hint cookie", { hint: true }],
    ["an enrolled factor", { nextLevel: "aal2" }],
  ])("sends a session with %s to /login/mfa and shows that screen", async (_name, state) => {
    expectRedirect(await visit("/portfolio", state), "/login/mfa");
    expectAllowed(await visit("/login/mfa", state));
  });

  it("lets a session at aal2 in", async () => {
    expectAllowed(await visit("/portfolio", { aal: "aal2", nextLevel: "aal2" }));
  });

  it("sends a person without session to /login", async () => {
    expectRedirect(await visit("/portfolio", { signedIn: false }), "/login");
  });
});
