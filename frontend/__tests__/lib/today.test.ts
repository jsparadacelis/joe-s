import { todayIsoDate } from "@/lib/today";

function withTimezone<T>(timezone: string, run: () => T): T {
  const previous = process.env.TZ;
  process.env.TZ = timezone;
  try {
    return run();
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
}

describe("todayIsoDate", () => {
  it("formats the local date as yyyy-mm-dd, with zero padding", () => {
    expect(todayIsoDate(new Date(2026, 0, 5, 23, 59))).toBe("2026-01-05");
    expect(todayIsoDate(new Date(2026, 11, 10, 0, 1))).toBe("2026-12-10");
  });

  it("takes the Madrid local date of the instant, not its UTC date", () => {
    withTimezone("Europe/Madrid", () => {
      expect(todayIsoDate(new Date("2026-03-29T22:30:00Z"))).toBe("2026-03-30");
      expect(todayIsoDate(new Date("2026-01-15T23:30:00Z"))).toBe("2026-01-16");
    });
  });
});
