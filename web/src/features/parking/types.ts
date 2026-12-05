// Shared by the web app and the Node scripts (seed / simulate), so keep this
// file free of Firebase imports. See docs/INTEGRATION.md for the Firestore contract.
//
// Every parking lot is self-contained:
//   lots/{lotId}                         the lot's Layout (name + map geometry)
//   lots/{lotId}/slots/{slotId}          SlotState written by the inference servers
//   lots/{lotId}/heartbeats/{serverId}   which of the lot's cameras are alive

export const LOTS_COLLECTION = "lots";

export const paths = {
  lot: (lotId: string) => `${LOTS_COLLECTION}/${lotId}`,
  slots: (lotId: string) => `${LOTS_COLLECTION}/${lotId}/slots`,
  heartbeats: (lotId: string) => `${LOTS_COLLECTION}/${lotId}/heartbeats`,
};

/** Lot ids appear in Firestore paths and URLs, so keep them simple. */
export const LOT_ID_PATTERN = /^[a-z0-9][a-z0-9-]*$/;

export interface Point {
  x: number;
  y: number;
}

export interface Rect extends Point {
  w: number;
  h: number;
}

export interface LayoutSlot extends Rect {
  id: string;
  zoneId: string;
  cameraId: string;
}

export interface Zone extends Rect {
  id: string;
  name: string;
  label: Point;
  /** Only the zone letter is drawn, centred on `label`. Otherwise the zone gets a full heading and a backing plate. */
  compact?: boolean;
}

export interface Building {
  name: string;
  outline: Point[];
  label: Point;
}

/** Dashed centre line of a driving lane. */
export interface Lane {
  points: Point[];
}

export interface Entrance extends Point {
  kind: "in" | "out";
  label: string;
}

/**
 * One lot's static description and map geometry, stored once in `lots/{lotId}`. Map units are
 * arbitrary; the builder uses CSS pixels on a phone. Optional fields are missing from lots
 * seeded before the app had a lot list.
 */
export interface Layout {
  /** Short name, e.g. "Lot 1". */
  name: string;
  /** The building it serves, e.g. "Building 1". */
  building?: string;
  /** e.g. "3 rows", "L-shape". */
  shape?: string;
  /** Where it is relative to the building, e.g. "L-shape around Building 2". */
  location?: string;
  width: number;
  height: number;
  zones: Zone[];
  buildings?: Building[];
  lanes?: Lane[];
  entrances: Entrance[];
  slots: LayoutSlot[];
}

/** What the inference server writes to `lots/{lotId}/slots/{slotId}`. */
export type SlotStatus = "empty" | "occupied";

/** A slot document after reading it from Firestore (timestamps as epoch ms). */
export interface SlotState {
  status: SlotStatus;
  confidence: number;
  updatedAt: number;
}

/** What the app shows. `unknown` = no data, or its camera stopped reporting. */
export type DisplayStatus = SlotStatus | "unknown";
