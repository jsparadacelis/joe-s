/**
 * @jest-environment node
 *
 * RGB-56 · integration test against the real Supabase client (no network, fake URL and key).
 * It uses auth-js (the auth layer of the Supabase client; the full client needs a WebSocket that Node 20 lacks).
 * It proves the library forwards `queryParams.prompt` to the authorization URL, which is how Google
 * is asked to show its account picker. It tests the library, not our code.
 */
import { AuthClient } from "@supabase/auth-js";

const CALLBACK = "https://app.example.test/auth/callback";

describe("Supabase OAuth authorization URL", () => {
  it("forwards prompt=select_account and the redirect URL", async () => {
    const client = new AuthClient({
      url: "https://example.supabase.co/auth/v1",
      headers: { apikey: "fake-anon-key" },
      storageKey: "test-auth",
      persistSession: false,
      autoRefreshToken: false,
    });
    const { data, error } = await client.signInWithOAuth({
      provider: "google",
      options: { redirectTo: CALLBACK, queryParams: { prompt: "select_account" }, skipBrowserRedirect: true },
    });
    expect(error).toBeNull();
    const url = new URL(data.url as string);
    expect(url.origin).toBe("https://example.supabase.co");
    expect(url.searchParams.get("provider")).toBe("google");
    expect(url.searchParams.get("prompt")).toBe("select_account");
    expect(url.searchParams.get("redirect_to")).toBe(CALLBACK);
  });
});
