import { describe, expect, it } from "vitest";
import type { SlotStatus } from "../../src/features/parking/types.ts";
import { dailyOccupancy, nextStatus } from "./traffic.ts";

describe("dailyOccupancy", () => {
  it("uses the lot's local time, not the server's", () => {
    // 04:00 UTC = 12:00 in Taipei (UTC+8), the peak
    expect(dailyOccupancy(new Date("2026-10-22T04:00:00Z"), "Asia/Taipei")).toBeCloseTo(0.97);
    expect(dailyOccupancy(new Date("2026-10-22T19:00:00Z"), "Asia/Taipei")).toBeCloseTo(0.05);
  });

  it("interpolates between hours", () => {
    expect(dailyOccupancy(new Date("2026-10-22T04:30:00Z"), "Asia/Taipei")).toBeCloseTo(0.96);
  });
});

describe("nextStatus", () => {
  // Deterministic PRNG so the statistical check is stable
  const lcg = (seed: number) => () => ((seed = (seed * 1664525 + 1013904223) % 2 ** 32) / 2 ** 32);

  it.each([0.1, 0.5, 0.95])("settles at the target occupancy %s", (target) => {
    const random = lcg(42);
    let slots: SlotStatus[] = Array.from({ length: 200 }, () => "empty");
    let occupied = 0;
    const ticks = 3000;
    for (let t = 0; t < ticks; t++) {
      slots = slots.map((s) => nextStatus(s, target, 0.02, random));
      if (t >= 1000) occupied += slots.filter((s) => s === "occupied").length;
    }
    expect(occupied / (2000 * slots.length)).toBeCloseTo(target, 1);
  });

  it("never changes anything at rate 0", () => {
    expect(nextStatus("empty", 1, 0)).toBe("empty");
    expect(nextStatus("occupied", 0, 0)).toBe("occupied");
  });
});
