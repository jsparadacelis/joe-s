/**
 * RGB-53 review fix 1 · inviting from the header refreshes «Equipo del estudio».
 *   - InviteButton calls notifyMembersChanged() when the invitation is created (never when it fails).
 *   - TeamEditor listens to MEMBERS_CHANGED_EVENT and reloads its list; it stops listening on unmount.
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { InviteButton } from "@/components/layout/InviteButton";
import { TeamEditor } from "@/components/settings/TeamEditor";
import { ApiError } from "@/lib/api";
import { MEMBERS_CHANGED_EVENT, notifyMembersChanged, type Member } from "@/lib/members";

const PARTNER: Member = { id: "m-1", email: "socia@example.com", role: "partner", qualifications: [], status: "active" };
const INVITED: Member = { id: "m-2", email: "ana@example.com", role: "architect", qualifications: [], status: "invited" };
const NEW_MEMBER: Member = { id: "m-9", email: "nuevo@example.com", role: "architect", qualifications: [], status: "invited" };
const OLD_LIST = [PARTNER, INVITED];
const NEW_LIST = [PARTNER, INVITED, NEW_MEMBER];

const trigger = () => screen.getByRole("button", { name: "Invitar a alguien" });
const dialog = () => screen.getByRole("dialog", { name: "Invitar a alguien" });
const teamTable = () => screen.getByRole("table", { name: "Equipo del estudio" });

async function inviteFromHeader(user: ReturnType<typeof userEvent.setup>, email = "nuevo@example.com") {
  await user.click(trigger());
  await user.type(within(dialog()).getByLabelText("Correo electrónico"), email);
  await user.click(within(dialog()).getByRole("button", { name: "Invitar" }));
}

function renderBoth(inviter: jest.Mock, fetcher: jest.Mock) {
  const user = userEvent.setup();
  const view = render(
    <>
      <InviteButton inviter={inviter} clipboard={{ writeText: jest.fn().mockResolvedValue(undefined) }} />
      <TeamEditor fetcher={fetcher} inviter={jest.fn()} revoker={jest.fn()} />
    </>,
  );
  return { user, ...view };
}

describe("header invite refreshes the study team list", () => {
  it("shows the new member in the TeamEditor table after inviting from the header dialog", async () => {
    const inviter = jest.fn().mockResolvedValue(NEW_MEMBER);
    const fetcher = jest.fn().mockResolvedValueOnce(OLD_LIST).mockResolvedValue(NEW_LIST);
    const { user } = renderBoth(inviter, fetcher);
    await screen.findByRole("table", { name: "Equipo del estudio" });
    const tableBefore = teamTable();
    expect(within(tableBefore).queryByText("nuevo@example.com")).not.toBeInTheDocument();

    await inviteFromHeader(user);

    await within(dialog()).findByText("Invitación creada para nuevo@example.com.");
    expect(await within(teamTable()).findByText("nuevo@example.com")).toBeInTheDocument();
    expect(fetcher).toHaveBeenCalledTimes(2);
    // Same table node: the list was reloaded in place, nothing was remounted.
    expect(teamTable()).toBe(tableBefore);
  });

  it("does not reload the list when the invitation fails", async () => {
    const inviter = jest.fn().mockRejectedValue(new ApiError(500, "unexpected_error", "Ocurrió un error inesperado. Inténtalo de nuevo."));
    const fetcher = jest.fn().mockResolvedValueOnce(OLD_LIST).mockResolvedValue(NEW_LIST);
    const { user } = renderBoth(inviter, fetcher);
    await screen.findByRole("table", { name: "Equipo del estudio" });

    await inviteFromHeader(user);

    await within(dialog()).findByText("Ocurrió un error inesperado. Inténtalo de nuevo.");
    expect(inviter).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(within(teamTable()).queryByText("nuevo@example.com")).not.toBeInTheDocument();
  });
});

describe("InviteButton members changed signal", () => {
  let listener: jest.Mock;
  beforeEach(() => {
    listener = jest.fn();
    window.addEventListener("rgb:members-changed", listener);
  });
  afterEach(() => window.removeEventListener("rgb:members-changed", listener));

  it("announces the change once when the invitation is created", async () => {
    const user = userEvent.setup();
    render(<InviteButton inviter={jest.fn().mockResolvedValue(NEW_MEMBER)} />);
    await inviteFromHeader(user);
    await within(dialog()).findByText("Invitación creada para nuevo@example.com.");
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("does not announce anything when the invitation fails", async () => {
    const user = userEvent.setup();
    const error = new ApiError(409, "member_already_exists", "Esa persona ya está en el equipo.");
    render(<InviteButton inviter={jest.fn().mockRejectedValue(error)} />);
    await inviteFromHeader(user);
    await within(dialog()).findByText("Esa persona ya está en el equipo.");
    expect(listener).not.toHaveBeenCalled();
  });
});

describe("TeamEditor members changed listener", () => {
  it("reloads the list when the event is dispatched", async () => {
    const fetcher = jest.fn().mockResolvedValueOnce(OLD_LIST).mockResolvedValue(NEW_LIST);
    render(<TeamEditor fetcher={fetcher} inviter={jest.fn()} revoker={jest.fn()} />);
    await screen.findByRole("table", { name: "Equipo del estudio" });

    window.dispatchEvent(new CustomEvent(MEMBERS_CHANGED_EVENT));

    expect(await within(teamTable()).findByText("nuevo@example.com")).toBeInTheDocument();
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("stops listening after unmount (no fetch after unmount)", async () => {
    const fetcher = jest.fn().mockResolvedValue(OLD_LIST);
    const { unmount } = render(<TeamEditor fetcher={fetcher} inviter={jest.fn()} revoker={jest.fn()} />);
    await screen.findByRole("table", { name: "Equipo del estudio" });
    expect(fetcher).toHaveBeenCalledTimes(1);

    unmount();
    notifyMembersChanged();
    // Let any pending listener run before checking that nothing fetched.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
