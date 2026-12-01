import type { Aisle, Direction, Layout, LayoutSlot, Zone } from "../../src/features/parking/types.ts";

export interface LotConfig {
  name: string;
  /** Pairs of zone ids; each pair is one island of two back-to-back rows. */
  islands: [string, string][];
  slotsPerRow: number;
  slotsPerCamera: number;
  geometry?: Partial<Geometry>;
}

interface Geometry {
  slotW: number;
  slotH: number;
  aisle: number;
  pad: number;
}

const DEFAULT_GEOMETRY: Geometry = { slotW: 25, slotH: 50, aisle: 60, pad: 10 };

const pad2 = (n: number) => String(n).padStart(2, "0");

/**
 * Builds a one-way loop lot: enter bottom-left, drive north up the left aisle,
 * east along the cross aisles, south down the right aisle, exit bottom-right.
 */
export function buildLayout(config: LotConfig): Layout {
  const { slotW, slotH, aisle, pad } = { ...DEFAULT_GEOMETRY, ...config.geometry };
  const zoneIds = config.islands.flat();
  if (new Set(zoneIds).size !== zoneIds.length) throw new Error("Zone ids must be unique");

  const rowLen = config.slotsPerRow * slotW;
  const innerX = pad + aisle;
  const islandStep = aisle + 2 * slotH;
  const width = 2 * pad + 2 * aisle + rowLen;
  const height = 2 * pad + (config.islands.length + 1) * aisle + config.islands.length * 2 * slotH;

  const aisles: Aisle[] = [
    { x: pad, y: pad, w: aisle, h: height - 2 * pad, dir: "n" },
    { x: width - pad - aisle, y: pad, w: aisle, h: height - 2 * pad, dir: "s" },
  ];
  for (let i = 0; i <= config.islands.length; i++) {
    aisles.push({ x: innerX, y: pad + i * islandStep, w: rowLen, h: aisle, dir: "e" });
  }

  const zones: Zone[] = [];
  const slots: LayoutSlot[] = [];
  let cameraCount = 0;

  const addRow = (zoneId: string, y: number, facing: Direction) => {
    zones.push({
      id: zoneId,
      name: `Zone ${zoneId}`,
      x: innerX,
      y,
      w: rowLen,
      h: slotH,
      label: facing === "n" ? { x: innerX + 4, y: y - 10 } : { x: innerX + 4, y: y + slotH + 18 },
    });
    let cameraId = "";
    for (let s = 0; s < config.slotsPerRow; s++) {
      if (s % config.slotsPerCamera === 0) cameraId = `cam-${pad2(++cameraCount)}`;
      slots.push({ id: `${zoneId}${pad2(s + 1)}`, zoneId, cameraId, facing, x: innerX + s * slotW, y, w: slotW, h: slotH });
    }
  };

  config.islands.forEach(([top, bottom], i) => {
    const y = pad + aisle + i * islandStep;
    addRow(top, y, "n");
    addRow(bottom, y + slotH, "s");
  });

  return {
    name: config.name,
    width,
    height,
    zones,
    aisles,
    entrances: [
      { x: pad + aisle / 2, y: height - pad, kind: "in", label: "IN" },
      { x: width - pad - aisle / 2, y: height - pad, kind: "out", label: "OUT" },
    ],
    slots,
  };
}
