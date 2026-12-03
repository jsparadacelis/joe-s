/**
 * RGB-58 · `@/components/auth/AccountMenu` and the second factor switch (NEXT_PUBLIC_MFA_REQUIRED).
 *   - On (default): a 403 mfa_required from GET /api/me sets the hint cookie and goes to /login/mfa.
 *   - Off: the same answer is an ordinary error. Account visible without a role, no redirect, no cookie,
 *     no sign-out: the proxy would send /login/mfa back to "/" and the person would loop.
 *   - Every other access rejection works the same in both positions.
 */
import { render, screen, waitFor } from "@testing-library/react";
import { AccountMenu } from "@/components/auth/AccountMenu";
import { ApiError } from "@/lib/api";
import { MFA_HINT_COOKIE } from "@/lib/auth";
import { fetchMe } from "@/lib/me";

const mockRouter = { replace: jest.fn(), refresh: jest.fn() };
const mockSupabase = { auth: { getSession: jest.fn(), signOut: jest.fn() } };

jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/lib/supabase/client", () => ({
  getSupabaseBrowserClient: () => mockSupabase,
  getAuthClient: () => mockSupabase,
  getBrowserToken: async () => "token-example",
}));
jest.mock("@/lib/me", () => ({ ...jest.requireActual("@/lib/me"), fetchMe: jest.fn() }));

const fetchMeMock = fetchMe as jest.MockedFunction<typeof fetchMe>;
const originalSwitch = process.env.NEXT_PUBLIC_MFA_REQUIRED;

function setSwitch(value: string | undefined) {
  if (value === undefined) delete process.env.NEXT_PUBLIC_MFA_REQUIRED;
  else process.env.NEXT_PUBLIC_MFA_REQUIRED = value;
}

const clearHint = () => {
  document.cookie = `${MFA_HINT_COOKIE}=; path=/; Max-Age=0`;
};

/** Lets the effect's promise chain finish, so "nothing happened" is not checked too early. */
const settle = () => waitFor(() => expect(fetchMeMock).toHaveBeenCalled()).then(() => new Promise((resolve) => setTimeout(resolve, 0)));

beforeEach(() => {
  jest.clearAllMocks();
  clearHint();
  mockSupabase.auth.getSession.mockResolvedValue({ data: { session: { user: { email: "ana@example.com" } } } });
  mockSupabase.auth.signOut.mockResolvedValue({ error: null });
});

afterEach(() => {
  setSwitch(originalSwitch);
  clearHint();
});

describe("AccountMenu · second factor switched off", () => {
  beforeEach(() => setSwitch("false"));

  it("keeps the account visible without a role when the API still asks for the second factor", async () => {
    fetchMeMock.mockRejectedValue(new ApiError(403, "mfa_required", "x"));
    render(<AccountMenu />);
    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(screen.getByText("Sin rol")).toBeInTheDocument();
  });

  it("neither redirects, nor sets the hint cookie, nor signs out on mfa_required", async () => {
    fetchMeMock.mockRejectedValue(new ApiError(403, "mfa_required", "x"));
    render(<AccountMenu />);
    await settle();
    expect(mockRouter.replace).not.toHaveBeenCalled();
    expect(document.cookie).not.toContain(MFA_HINT_COOKIE);
    expect(mockSupabase.auth.signOut).not.toHaveBeenCalled();
  });

  it("shows the account with its role when the API answers", async () => {
    fetchMeMock.mockResolvedValue({ role: "partner", qualifications: [] });
    render(<AccountMenu />);
    expect(await screen.findByText("Socio")).toBeInTheDocument();
    expect(mockRouter.replace).not.toHaveBeenCalled();
  });
});

describe("AccountMenu · second factor switched on", () => {
  it.each([undefined, "true"])("goes to /login/mfa with the hint cookie and the session open (variable: %p)", async (value) => {
    setSwitch(value);
    fetchMeMock.mockRejectedValue(new ApiError(403, "mfa_required", "x"));
    render(<AccountMenu />);
    await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login/mfa"));
    expect(document.cookie).toContain(`${MFA_HINT_COOKIE}=1`);
    expect(mockSupabase.auth.signOut).not.toHaveBeenCalled();
    expect(screen.queryByText("ana@example.com")).not.toBeInTheDocument();
  });
});

describe.each(["false", "true"])("AccountMenu · other answers (variable: %p)", (value) => {
  beforeEach(() => setSwitch(value));

  it.each(["not_invited", "member_revoked", "email_not_verified"])("signs out and goes to /login on %s, clearing the hint", async (code) => {
    document.cookie = `${MFA_HINT_COOKIE}=1; path=/`;
    fetchMeMock.mockRejectedValue(new ApiError(403, code, "x"));
    render(<AccountMenu />);
    await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith(`/login?error=${code}`));
    expect(mockSupabase.auth.signOut).toHaveBeenCalledTimes(1);
    expect(document.cookie).not.toContain(MFA_HINT_COOKIE);
  });

  it("signs out and goes to /login on a 401", async () => {
    fetchMeMock.mockRejectedValue(new ApiError(401, "unauthenticated", "x"));
    render(<AccountMenu />);
    await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login"));
    expect(mockSupabase.auth.signOut).toHaveBeenCalledTimes(1);
  });

  it("keeps the account visible without a role on an ordinary error", async () => {
    fetchMeMock.mockRejectedValue(new ApiError(500, "unexpected_error", "x"));
    render(<AccountMenu />);
    expect(await screen.findByText("Sin rol")).toBeInTheDocument();
    expect(mockRouter.replace).not.toHaveBeenCalled();
    expect(mockSupabase.auth.signOut).not.toHaveBeenCalled();
  });
});
