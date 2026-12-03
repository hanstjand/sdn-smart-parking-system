import { describe, expect, it } from "vitest";
import { buildLayout } from "../../../scripts/lib/build-layout.ts";
import {
  availabilityLevel,
  recommendedLot,
  REROUTING_FOR_MS,
  resolveStatus,
  STALE_AFTER_MS,
  summarize,
  type LotSummary,
} from "./summary.ts";
import type { DisplayStatus, SlotState } from "./types.ts";

const NOW = 1_000_000;
const layout = buildLayout({ name: "Test", building: "B", shape: "l", zones: ["A", "B"], slotsPerZone: 10, slotsPerCamera: 5 });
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
    [counts(21), "available"],
    [counts(20), "almost-full"],
    [counts(0), "full"],
    [counts(50, 5), "partial"],
    [counts(0, 5), "partial"],
    [counts(0, 100), "unknown"],
    [{ total: 0, available: 0, occupied: 0, unknown: 0 }, "unknown"],
  ] as const)("%o → %s", (c, level) => {
    expect(availabilityLevel(c)).toBe(level);
  });
});

describe("summarize", () => {
  const statuses = new Map<string, DisplayStatus>(layout.slots.map((s) => [s.id, s.zoneId === "A" ? "empty" : "occupied"]));
  statuses.set("B10", "unknown");
  const seenWith = (cam04?: number) =>
    new Map([
      ["cam-01", NOW],
      ["cam-02", NOW - 2_000],
      ["cam-03", NOW],
      ...(cam04 === undefined ? [] : [["cam-04", cam04] as const]),
    ]);

  it("counts slots and lists offline cameras", () => {
    expect(summarize(layout, statuses, seenWith(), NOW)).toEqual({
      total: 20,
      available: 10,
      occupied: 9,
      unknown: 1,
      level: "partial",
      cameraCount: 4,
      offlineCameras: ["cam-04"],
      rerouting: false,
      lastUpdated: NOW,
    });
  });

  it("reports rerouting only for a while after a camera goes quiet", () => {
    expect(summarize(layout, statuses, seenWith(NOW), NOW).rerouting).toBe(false);
    expect(summarize(layout, statuses, seenWith(NOW - STALE_AFTER_MS - 1), NOW).rerouting).toBe(true);
    expect(summarize(layout, statuses, seenWith(NOW - REROUTING_FOR_MS - 1), NOW).rerouting).toBe(false);
  });

  it("has no last update before any camera reports", () => {
    expect(summarize(layout, new Map(), new Map(), NOW).lastUpdated).toBeNull();
  });
});

describe("recommendedLot", () => {
  const lot = (id: string, level: LotSummary["level"], available: number) => ({ id, summary: { level, available } as LotSummary });

  it("picks the most free slots among lots with complete data, first on a tie", () => {
    expect(recommendedLot([lot("a", "available", 9), lot("b", "available", 12), lot("c", "available", 12)])).toBe("b");
    expect(recommendedLot([lot("a", "available", 9), lot("b", "partial", 20)])).toBe("a");
  });

  it("recommends nothing while loading or when every lot is (almost) full", () => {
    expect(recommendedLot([{ id: "a", summary: null }, lot("b", "almost-full", 4), lot("c", "full", 0)])).toBeNull();
  });
});
