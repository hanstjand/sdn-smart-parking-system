import type { Aisle, Direction, Layout, LayoutSlot, Zone } from "../../src/features/parking/types.ts";

export interface LotConfig {
  name: string;
  /**
   * Zone ids per island. A pair is two back-to-back rows (first opens north, second south);
   * a single id is a one-row island that opens as `singleRowFacing` says.
   */
  islands: ([string, string] | [string])[];
  /** Which aisle a one-row island opens to: "n" (above, default) or "s" (below). */
  singleRowFacing?: "n" | "s";
  /** Traffic direction of the bottom cross aisle: "e" (default) or "w". */
  bottomAisleDir?: "e" | "w";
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
  const width = 2 * pad + 2 * aisle + rowLen;

  // Top y of each island and of each cross aisle; one-row islands are half as tall.
  const islandY: number[] = [];
  const aisleY: number[] = [pad];
  let y = pad + aisle;
  for (const island of config.islands) {
    islandY.push(y);
    y += island.length * slotH;
    aisleY.push(y);
    y += aisle;
  }
  const height = y + pad;

  const aisles: Aisle[] = [
    { x: pad, y: pad, w: aisle, h: height - 2 * pad, dir: "n" },
    { x: width - pad - aisle, y: pad, w: aisle, h: height - 2 * pad, dir: "s" },
  ];
  aisleY.forEach((ay, i) => {
    const dir = i === aisleY.length - 1 ? (config.bottomAisleDir ?? "e") : "e";
    aisles.push({ x: innerX, y: ay, w: rowLen, h: aisle, dir });
  });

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
    if (bottom === undefined) return addRow(top, islandY[i], config.singleRowFacing ?? "n");
    addRow(top, islandY[i], "n");
    addRow(bottom, islandY[i] + slotH, "s");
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
