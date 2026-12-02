import { describe, expect, it } from "vitest";
import { LOT_ID_PATTERN } from "../../src/features/parking/types.ts";
import { LOTS } from "../layout-config.ts";
import { buildLayout } from "./build-layout.ts";

describe("buildLayout", () => {
  const layout = buildLayout(LOTS["ntust-main"]);

  it("builds the 30-slot Unity lot with 6 cameras of 5 slots", () => {
    expect(layout.slots).toHaveLength(30);
    expect(layout.zones.map((z) => z.id)).toEqual(["A", "B", "C"]);

    const perCamera = Map.groupBy(layout.slots, (s) => s.cameraId);
    expect([...perCamera.keys()]).toEqual(["cam-01", "cam-02", "cam-03", "cam-04", "cam-05", "cam-06"]);
    expect([...perCamera.values()].every((slots) => slots.length === 5)).toBe(true);
    expect(perCamera.get("cam-03")?.map((s) => s.id)).toEqual(["B01", "B02", "B03", "B04", "B05"]);
    expect(perCamera.get("cam-06")?.map((s) => s.id)).toEqual(["C06", "C07", "C08", "C09", "C10"]);
  });

  it("puts each one-row zone between two aisles, opening south like the Unity scene", () => {
    for (const zone of layout.zones) {
      expect(layout.aisles.some((a) => a.x > 10 && a.y + a.h === zone.y)).toBe(true);
      expect(layout.aisles.some((a) => a.x > 10 && a.y === zone.y + zone.h)).toBe(true);
    }
    expect(layout.slots.every((s) => s.facing === "s")).toBe(true);
    const cross = layout.aisles.filter((a) => a.dir === "e" || a.dir === "w").sort((a, b) => a.y - b.y);
    expect(cross.map((a) => a.dir)).toEqual(["e", "e", "e", "w"]);
  });

  it("opens a one-row island north by default", () => {
    const l = buildLayout({ name: "T", islands: [["A"]], slotsPerRow: 5, slotsPerCamera: 5 });
    expect(l.slots.every((s) => s.facing === "n")).toBe(true);
  });

  it("gives every slot a unique id inside the lot bounds", () => {
    expect(new Set(layout.slots.map((s) => s.id)).size).toBe(layout.slots.length);
    for (const s of layout.slots) {
      expect(s.x).toBeGreaterThanOrEqual(0);
      expect(s.y).toBeGreaterThanOrEqual(0);
      expect(s.x + s.w).toBeLessThanOrEqual(layout.width);
      expect(s.y + s.h).toBeLessThanOrEqual(layout.height);
    }
  });

  it("opens the first row of a two-row island north and the second south", () => {
    const l = buildLayout({ name: "T", islands: [["A", "B"]], slotsPerRow: 5, slotsPerCamera: 5 });
    expect(l.slots.find((s) => s.id === "A01")?.facing).toBe("n");
    expect(l.slots.find((s) => s.id === "B01")?.facing).toBe("s");
  });

  it("rejects duplicate zone ids", () => {
    expect(() => buildLayout({ ...LOTS["ntust-main"], islands: [["A", "A"]] })).toThrow();
  });
});

describe("LOTS config", () => {
  it.each(Object.entries(LOTS))("%s has a valid id and builds", (lotId, config) => {
    expect(lotId).toMatch(LOT_ID_PATTERN);
    const layout = buildLayout(config);
    expect(new Set(layout.slots.map((s) => s.id)).size).toBe(layout.slots.length);
  });
});
