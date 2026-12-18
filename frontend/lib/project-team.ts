import { request as defaultRequest, type ApiRequest } from "@/lib/api";
import { getAuthMode } from "@/lib/auth";
import { fetchMe, qualificationLabel, roleLabel } from "@/lib/me";
import type { Member } from "@/lib/members";

/** RGB-49 · project team: list, assign and remove project functions (`/api/projects/{code}/members`, RGB-4). */

export type ProjectAssignment = { id: string; member_id: string; role: string };

export type TeamRow = { id: string; memberId: string; email: string; role: string; roleLabel: string };

export const PROJECT_ROLES: string[] = [
  "project_director",
  "technical_lead",
  "architect",
  "site_collaborator",
  "licensed_signatory",
  "site_management",
  "sponsor",
];

/** Functions of signature: the API demands the matching qualification of the person. */
export const SIGNING_ROLES: string[] = ["licensed_signatory", "site_management", "sponsor"];

export const UNKNOWN_PERSON = "Persona desconocida";

export function projectRoleLabel(role: string): string {
  if (SIGNING_ROLES.includes(role)) return qualificationLabel(role);
  return PROJECT_ROLES.includes(role) ? roleLabel(role) : "Otra función";
}

export function requiredQualificationLabel(role: string): string | null {
  return SIGNING_ROLES.includes(role) ? qualificationLabel(role) : null;
}

const membersPath = (code: string) => `/api/projects/${encodeURIComponent(code)}/members`;

export async function fetchProjectTeam(code: string, request: ApiRequest = defaultRequest): Promise<ProjectAssignment[]> {
  const { members } = await request<{ members: ProjectAssignment[] }>(membersPath(code), { method: "GET" });
  return members;
}

export function assignProjectRole(
  code: string,
  memberId: string,
  role: string,
  request: ApiRequest = defaultRequest,
): Promise<ProjectAssignment> {
  return request<ProjectAssignment>(membersPath(code), { method: "POST", body: { member_id: memberId, role } });
}

export function unassignProjectRole(code: string, assignmentId: string, request: ApiRequest = defaultRequest): Promise<ProjectAssignment> {
  return request<ProjectAssignment>(`${membersPath(code)}/${encodeURIComponent(assignmentId)}`, { method: "DELETE" });
}

export function buildTeamRows(assignments: ProjectAssignment[], members: Member[]): TeamRow[] {
  const emails = new Map(members.map((m) => [m.id, m.email]));
  return assignments.map((a) => ({
    id: a.id,
    memberId: a.member_id,
    email: emails.get(a.member_id) ?? UNKNOWN_PERSON,
    role: a.role,
    roleLabel: projectRoleLabel(a.role),
  }));
}

/** Who is looking at the team: study role from `/api/me`, email from the session (null in dev mode). */
export type Viewer = { role: string; email: string | null };

const STUDY_MANAGERS = ["partner", "director"];

/** Only a partner or a director gives or removes signing functions (backend manage_project_members.py). */
export function canManageSigning(viewer: Viewer | null): boolean {
  return viewer !== null && STUDY_MANAGERS.includes(viewer.role);
}

/**
 * Mirrors backend access/domain/policy.py: a partner or a director, or the person who holds the
 * "project_director" function in this project (the project function, not the study role).
 *
 * The API marks the caller's row with `is_self` in `GET /api/members`, so this works in dev mode too,
 * where there is no Supabase session and therefore no email. The email match is kept as a fallback.
 */
export function canManageTeam(viewer: Viewer | null, team: ProjectAssignment[], members: Member[]): boolean {
  if (viewer === null) return false;
  if (canManageSigning(viewer)) return true;
  const email = viewer.email?.toLowerCase();
  const me = members.find((m) => m.is_self) ?? (email ? members.find((m) => m.email.toLowerCase() === email) : undefined);
  if (!me) return false;
  return team.some((a) => a.member_id === me.id && a.role === "project_director");
}

/** Dev mode has no session, so only supabase mode loads the Supabase client to read the email. */
async function sessionEmail(): Promise<string | null> {
  if (getAuthMode() !== "supabase") return null;
  const { getSupabaseBrowserClient } = await import("@/lib/supabase/client");
  const { data } = await getSupabaseBrowserClient().auth.getSession();
  return data.session?.user.email ?? null;
}

export async function fetchViewer(request: ApiRequest = defaultRequest): Promise<Viewer> {
  const [me, email] = await Promise.all([fetchMe({ request }), sessionEmail()]);
  return { role: me.role, email };
}
