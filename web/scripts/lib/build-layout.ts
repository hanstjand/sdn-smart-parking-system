import type { Layout, LayoutSlot, Point, Rect, Zone } from "../../src/features/parking/types.ts";

export interface LotConfig {
  /** Short name, e.g. "Lot 1". The app lists lots sorted by name. */
  name: string;
  /** Building the lot serves; drawn on the map. */
  building: string;
  /**
   * - "rows": one horizontal row per zone below the building, any number of zones
   * - "l":    two zones around the building: bottom row, right column
   * - "u":    three zones around the building: left column, top row, right column
   */
  shape: "rows" | "l" | "u";
  /** Zone ids in the order above. Cameras are numbered in the same order. */
  zones: string[];
  slotsPerZone: number;
  slotsPerCamera: number;
}

/** Map width in layout units: the CSS pixels available on a 390 px wide phone. */
const WIDTH = 358;
/** Height of the maps where slots surround the building. */
const SURROUND_HEIGHT = 410;
/** Length of a vertical row of slots, whatever the number of slots in it. */
const COLUMN_LENGTH = 300;

const pad2 = (n: number) => String(n).padStart(2, "0");

type Drawing = Pick<Layout, "shape" | "location" | "height" | "buildings" | "lanes" | "entrances"> & { zones: Row[] };

/** A zone before its slots are generated. */
interface Row extends Rect {
  label: Point;
  compact?: boolean;
  /** Axis the slots are laid out along. */
  axis: "x" | "y";
  /** Slot 01 is at the right / bottom end instead of the left / top. */
  reversed?: boolean;
}

export function buildLayout(config: LotConfig): Layout {
  if (new Set(config.zones).size !== config.zones.length) throw new Error("Zone ids must be unique");
  const { zones: rows, ...drawing } = DRAW[config.shape](config);
  if (rows.length !== config.zones.length) {
    throw new Error(`Shape "${config.shape}" needs ${rows.length} zones, got ${config.zones.length}`);
  }

  const zones: Zone[] = [];
  const slots: LayoutSlot[] = [];
  const n = config.slotsPerZone;
  let cameraCount = 0;

  rows.forEach(({ axis, reversed, ...row }, z) => {
    const zoneId = config.zones[z];
    zones.push({ id: zoneId, name: `Zone ${zoneId}`, ...row });
    let cameraId = "";
    for (let i = 0; i < n; i++) {
      if (i % config.slotsPerCamera === 0) cameraId = `cam-${pad2(++cameraCount)}`;
      const at = reversed ? n - 1 - i : i;
      const rect =
        axis === "x"
          ? { x: row.x + (at * row.w) / n, y: row.y, w: row.w / n, h: row.h }
          : { x: row.x, y: row.y + (at * row.h) / n, w: row.w, h: row.h / n };
      slots.push({ id: `${zoneId}${pad2(i + 1)}`, zoneId, cameraId, ...rect });
    }
  });

  return { name: config.name, building: config.building, width: WIDTH, ...drawing, zones, slots };
}

const DRAW: Record<LotConfig["shape"], (config: LotConfig) => Drawing> = {
  rows({ building, zones }) {
    const pitch = 126; // heading + slots + lane
    const top = 104.5;
    const height = top + zones.length * pitch + 2.5;
    return {
      shape: zones.length === 1 ? "1 row" : `${zones.length} rows`,
      location: building,
      height,
      buildings: [{ name: building, outline: corners({ x: 13, y: 16, w: 332, h: 53 }), label: { x: WIDTH / 2, y: 42.5 } }],
      zones: zones.map((_, i) => ({
        axis: "x",
        x: 16.5,
        y: top + i * pitch,
        w: 325,
        h: 62,
        label: { x: 14, y: top + i * pitch - 10 },
      })),
      lanes: zones.map((_, i) => ({ points: [{ x: 12, y: top + 73 + i * pitch }, { x: 346, y: top + 73 + i * pitch }] })),
      entrances: [
        { x: 28, y: height - 16, kind: "in", label: "IN →" },
        { x: 325, y: height - 16, kind: "out", label: "← OUT" },
      ],
    };
  },

  l: ({ building }) => ({
    shape: "L-shape",
    location: `L-shape around ${building}`,
    height: SURROUND_HEIGHT,
    buildings: [{ name: building, outline: corners({ x: 41, y: 38, w: 221, h: 279 }), label: { x: 151.5, y: 177.5 } }],
    zones: [
      { axis: "x", x: 16, y: 351.5, w: 230, h: 41, compact: true, label: { x: 9, y: 348 } },
      { axis: "y", reversed: true, x: 310, y: 59.5, w: 43, h: COLUMN_LENGTH, compact: true, label: { x: 331.5, y: 33 } },
    ],
    lanes: [
      {
        points: [
          { x: 277, y: SURROUND_HEIGHT },
          { x: 277, y: 332 },
          { x: 19, y: 332 },
          { x: 19, y: 18 },
          { x: 295, y: 18 },
          { x: 295, y: SURROUND_HEIGHT },
        ],
      },
    ],
    entrances: [
      { x: 251, y: 400, kind: "out", label: "OUT" },
      { x: 316, y: 397, kind: "in", label: "IN ↑" },
    ],
  }),

  u: ({ building }) => ({
    shape: "U-shape",
    location: `U-shape around ${building}`,
    height: SURROUND_HEIGHT,
    buildings: [
      {
        name: building,
        outline: [
          { x: 85, y: 74 },
          { x: 272, y: 74 },
          { x: 272, y: 200 },
          { x: 158, y: 200 },
          { x: 158, y: 362 },
          { x: 85, y: 362 },
        ],
        label: { x: 178.5, y: 137 },
      },
    ],
    zones: [
      { axis: "y", x: 4.5, y: 59.5, w: 43, h: COLUMN_LENGTH, compact: true, label: { x: 24, y: 51 } },
      { axis: "x", reversed: true, x: 53, y: 5, w: 248, h: 41, compact: true, label: { x: 20, y: 25 } },
      { axis: "y", reversed: true, x: 310.5, y: 59.5, w: 43, h: COLUMN_LENGTH, compact: true, label: { x: 331, y: 51 } },
    ],
    lanes: [
      {
        points: [
          { x: 66, y: SURROUND_HEIGHT },
          { x: 66, y: 56 },
          { x: 292, y: 56 },
          { x: 292, y: SURROUND_HEIGHT },
        ],
      },
    ],
    entrances: [
      { x: 40, y: 397, kind: "out", label: "OUT ↓" },
      { x: 313, y: 397, kind: "in", label: "IN ↑" },
    ],
  }),
};

function corners({ x, y, w, h }: Rect): Point[] {
  return [
    { x, y },
    { x: x + w, y },
    { x: x + w, y: y + h },
    { x, y: y + h },
  ];
}
