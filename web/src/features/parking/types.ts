// Shared by the web app and the Node scripts (seed / simulate), so keep this
// file free of Firebase imports. See docs/INTEGRATION.md for the Firestore contract.

export const COLLECTIONS = {
  layout: "layout",
  slots: "slots",
  heartbeats: "heartbeats",
} as const;

export const LAYOUT_DOC_ID = "main";

/** Compass direction: which side a slot opens to, or which way traffic flows in an aisle. */
export type Direction = "n" | "s" | "e" | "w";

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface LayoutSlot extends Rect {
  id: string;
  zoneId: string;
  cameraId: string;
  facing: Direction;
}

export interface Zone extends Rect {
  id: string;
  name: string;
  /** Where the zone name is drawn (in the aisle its slots open to). */
  label: { x: number; y: number };
}

export interface Aisle extends Rect {
  dir: Direction;
}

export interface Entrance {
  x: number;
  y: number;
  kind: "in" | "out";
  label: string;
}

/** Static geometry, stored once in `layout/main`. Units are arbitrary (1 unit ≈ 10 cm). */
export interface Layout {
  name: string;
  width: number;
  height: number;
  zones: Zone[];
  aisles: Aisle[];
  entrances: Entrance[];
  slots: LayoutSlot[];
}

/** What the inference server writes to `slots/{slotId}`. */
export type SlotStatus = "empty" | "occupied";

/** A slot document after reading it from Firestore (timestamps as epoch ms). */
export interface SlotState {
  status: SlotStatus;
  confidence: number;
  updatedAt: number;
}

/** What the app shows. `unknown` = no data, or its camera stopped reporting. */
export type DisplayStatus = SlotStatus | "unknown";
