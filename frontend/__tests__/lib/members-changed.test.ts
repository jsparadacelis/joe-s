/**
 * RGB-53 review fix 1 · contract for the "members changed" signal in `@/lib/members`:
 *   MEMBERS_CHANGED_EVENT = "rgb:members-changed"
 *   notifyMembersChanged(): void   dispatches a CustomEvent of that type on `window`.
 */
import { MEMBERS_CHANGED_EVENT, notifyMembersChanged } from "@/lib/members";

describe("members changed signal", () => {
  it("names the event rgb:members-changed", () => {
    expect(MEMBERS_CHANGED_EVENT).toBe("rgb:members-changed");
  });

  it("notifyMembersChanged dispatches one CustomEvent of that type on window", () => {
    const listener = jest.fn();
    window.addEventListener("rgb:members-changed", listener);
    try {
      notifyMembersChanged();
    } finally {
      window.removeEventListener("rgb:members-changed", listener);
    }
    expect(listener).toHaveBeenCalledTimes(1);
    const event = listener.mock.calls[0][0] as Event;
    expect(event).toBeInstanceOf(CustomEvent);
    expect(event.type).toBe("rgb:members-changed");
  });
});
