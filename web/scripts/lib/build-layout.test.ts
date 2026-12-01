import { describe, expect, it } from "vitest";
import { LOT_CONFIG } from "../layout-config.ts";
import { buildLayout } from "./build-layout.ts";

describe("buildLayout", () => {
  const layout = buildLayout(LOT_CONFIG);

  it("builds the default 120-slot lot with 24 cameras of 5 slots", () => {
    expect(layout.slots).toHaveLength(120);
    expect(layout.zones.map((z) => z.id)).toEqual(["A", "B", "C", "D", "E", "F"]);

    const perCamera = Map.groupBy(layout.slots, (s) => s.cameraId);
    expect(perCamera.size).toBe(24);
    expect([...perCamera.values()].every((slots) => slots.length === 5)).toBe(true);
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

  it("opens the first row of an island north and the second south", () => {
    expect(layout.slots.find((s) => s.id === "A01")?.facing).toBe("n");
    expect(layout.slots.find((s) => s.id === "B01")?.facing).toBe("s");
  });

  it("rejects duplicate zone ids", () => {
    expect(() => buildLayout({ ...LOT_CONFIG, islands: [["A", "A"]] })).toThrow();
  });
});
