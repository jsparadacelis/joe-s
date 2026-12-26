import { readFileSync } from "fs";
import path from "path";
import { reliefFromResponse } from "@/lib/relief-api";
import { calculateReadings } from "@/lib/relief-readings";

interface ReliefSlopeCase {
  name: string;
  description: string;
  response: Record<string, unknown> & { reference: string };
  expected_slope_pct: number | null;
}

const cases: ReliefSlopeCase[] = JSON.parse(
  readFileSync(path.join(__dirname, "../../../backend/tests/external_data/domain/relief_slope_cases.json"), "utf8"),
);

describe("relief slope parity with the backend", () => {
  it.each(cases.map((c) => [c.name, c] as const))("%s", (_name, shared) => {
    const relief = reliefFromResponse(shared.response, { reference: shared.response.reference, margin: 25, maxSide: 300 });
    const readings = calculateReadings(relief);
    const slope = readings === null ? null : Number(readings.meanSlope.toFixed(1));

    expect(slope).toBe(shared.expected_slope_pct);
  });
});
