import { describe, expect, it } from "vitest";
import { buildLayout } from "../../../scripts/lib/build-layout.ts";
import { availabilityLevel, bestZone, resolveStatus, STALE_AFTER_MS, summarize, type ZoneSummary } from "./summary.ts";
import type { DisplayStatus, SlotState } from "./types.ts";

const NOW = 1_000_000;
const layout = buildLayout({ name: "Test", islands: [["A", "B"]], slotsPerRow: 10, slotsPerCamera: 5 });
const [slotA01] = layout.slots;
const fresh = new Map([["cam-01", NOW - 1_000]]);
const empty: SlotState = { status: "empty", confidence: 0.9, updatedAt: NOW - 5_000 };

describe("resolveStatus", () => {
  it("uses the slot status while its camera is reporting", () => {
    expect(resolveStatus(slotA01, empty, fresh, NOW)).toBe("empty");
  });

  it("is unknown when the slot has no data", () => {
    expect(resolveStatus(slotA01, undefined, fresh, NOW)).toBe("unknown");
  });

  it("is unknown when the camera has gone quiet, even if the slot status is old but valid", () => {
    const stale = new Map([["cam-01", NOW - STALE_AFTER_MS - 1]]);
    expect(resolveStatus(slotA01, empty, stale, NOW)).toBe("unknown");
    expect(resolveStatus(slotA01, empty, new Map(), NOW)).toBe("unknown");
  });
});

describe("availabilityLevel", () => {
  const counts = (available: number, unknown = 0) => ({ total: 100, available, occupied: 100 - available - unknown, unknown });

  it.each([
    [counts(50), "available"],
    [counts(10), "available"],
    [counts(9), "almost-full"],
    [counts(0), "full"],
    [counts(0, 100), "unknown"],
    [{ total: 0, available: 0, occupied: 0, unknown: 0 }, "unknown"],
  ] as const)("%o → %s", (c, level) => {
    expect(availabilityLevel(c)).toBe(level);
  });
});

describe("summarize", () => {
  it("counts per zone and lists stale cameras", () => {
    const statuses = new Map<string, DisplayStatus>(layout.slots.map((s) => [s.id, s.zoneId === "A" ? "empty" : "occupied"]));
    statuses.set("B10", "unknown");
    const seen = new Map([
      ["cam-01", NOW],
      ["cam-02", NOW - 2_000],
      ["cam-03", NOW],
    ]);

    const summary = summarize(layout, statuses, seen, NOW);

    expect(summary).toMatchObject({ total: 20, available: 10, occupied: 9, unknown: 1, level: "available" });
    expect(summary.zones.map((z) => [z.zoneId, z.available, z.occupied, z.unknown])).toEqual([
      ["A", 10, 0, 0],
      ["B", 0, 9, 1],
    ]);
    expect(summary.staleCameras).toEqual(["cam-04"]);
    expect(summary.lastUpdated).toBe(NOW);
  });

  it("has no last update before any camera reports", () => {
    expect(summarize(layout, new Map(), new Map(), NOW).lastUpdated).toBeNull();
  });
});

describe("bestZone", () => {
  const zone = (zoneId: string, available: number): ZoneSummary => ({ zoneId, name: zoneId, total: 10, available, occupied: 0, unknown: 0 });

  it("picks the zone with the most free slots, first on a tie", () => {
    expect(bestZone([zone("A", 2), zone("B", 5), zone("C", 5)])?.zoneId).toBe("B");
  });

  it("returns null when the lot is full", () => {
    expect(bestZone([zone("A", 0), zone("B", 0)])).toBeNull();
  });
});
