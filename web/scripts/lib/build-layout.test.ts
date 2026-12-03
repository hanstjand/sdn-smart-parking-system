import { describe, expect, it } from "vitest";
import { LOT_ID_PATTERN } from "../../src/features/parking/types.ts";
import { LOTS } from "../layout-config.ts";
import { buildLayout, type LotConfig } from "./build-layout.ts";

const config = (shape: LotConfig["shape"], zones: string[]): LotConfig => ({
  name: "T",
  building: "Library",
  shape,
  zones,
  slotsPerZone: 10,
  slotsPerCamera: 5,
});

describe("buildLayout", () => {
  it("builds the 30-slot Unity lot with 6 cameras of 5 slots, numbered left to right", () => {
    const layout = buildLayout(LOTS["ntust-main"]);
    expect(layout.slots).toHaveLength(30);
    expect(layout.zones.map((z) => z.id)).toEqual(["A", "B", "C"]);

    const perCamera = Map.groupBy(layout.slots, (s) => s.cameraId);
    expect([...perCamera.keys()]).toEqual(["cam-01", "cam-02", "cam-03", "cam-04", "cam-05", "cam-06"]);
    expect(perCamera.get("cam-03")?.map((s) => s.id)).toEqual(["B01", "B02", "B03", "B04", "B05"]);
    expect(perCamera.get("cam-06")?.map((s) => s.id)).toEqual(["C06", "C07", "C08", "C09", "C10"]);

    const a = layout.slots.filter((s) => s.zoneId === "A");
    expect(a.every((s, i) => i === 0 || s.x > a[i - 1].x)).toBe(true);
  });

  it("puts an L around the building: A along the bottom, B up the right side", () => {
    const layout = buildLayout(config("l", ["A", "B"]));
    const slot = (id: string) => layout.slots.find((s) => s.id === id)!;
    expect(slot("A01").x).toBeLessThan(slot("A10").x);
    expect(slot("B01").y).toBeGreaterThan(slot("B10").y);
    expect(layout).toMatchObject({ shape: "L-shape", location: "L-shape around Library" });
  });

  it("numbers a U as drawn: A downwards, B right to left, C upwards", () => {
    const layout = buildLayout(config("u", ["A", "B", "C"]));
    const slot = (id: string) => layout.slots.find((s) => s.id === id)!;
    expect(slot("A01").y).toBeLessThan(slot("A10").y);
    expect(slot("B01").x).toBeGreaterThan(slot("B10").x);
    expect(slot("C01").y).toBeGreaterThan(slot("C10").y);
    expect(slot("B06").cameraId).toBe("cam-04");
  });

  it("rejects duplicate zone ids and the wrong number of zones for a shape", () => {
    expect(() => buildLayout(config("rows", ["A", "A"]))).toThrow("unique");
    expect(() => buildLayout(config("l", ["A"]))).toThrow("needs 2 zones");
    expect(() => buildLayout(config("u", ["A", "B"]))).toThrow("needs 3 zones");
  });
});

describe("LOTS config", () => {
  it.each(Object.entries(LOTS))("%s has a valid id and non-overlapping slots inside the map", (lotId, lot) => {
    expect(lotId).toMatch(LOT_ID_PATTERN);
    const { slots, width, height } = buildLayout(lot);
    expect(new Set(slots.map((s) => s.id)).size).toBe(slots.length);
    const eps = 1e-6;
    for (const s of slots) {
      expect(s.x).toBeGreaterThanOrEqual(0);
      expect(s.y).toBeGreaterThanOrEqual(0);
      expect(s.x + s.w).toBeLessThanOrEqual(width);
      expect(s.y + s.h).toBeLessThanOrEqual(height);
      const overlaps = slots.filter(
        (o) => o !== s && o.x < s.x + s.w - eps && s.x < o.x + o.w - eps && o.y < s.y + s.h - eps && s.y < o.y + o.h - eps,
      );
      expect(overlaps.map((o) => o.id)).toEqual([]);
    }
  });
});
