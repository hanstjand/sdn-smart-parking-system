import type { LotConfig } from "./lib/build-layout.ts";

// One entry per parking lot. The key is the lot id: it becomes the Firestore path
// `lots/{lotId}` and the app URL `/{lotId}`, so use lowercase letters, digits and dashes.
// Add or edit a lot here, then run `npm run seed`. The app needs no changes.
//
// `name`, `building` and the shape are what drivers see in the lot list. Slot ids (A01) and
// camera ids (cam-01) only need to be unique within their own lot.
export const LOTS: Record<string, LotConfig> = {
  // Matches the Unity scene: zones A, B, C × 10 slots = 30 slots, 5 slots per camera = 6 cameras
  // (cam-01 … cam-06 = CAM-A1, CAM-A2, CAM-B1, CAM-B2, CAM-C1, CAM-C2). The real pipeline writes
  // to this id, so don't rename it.
  "ntust-main": {
    name: "Lot 1",
    building: "Building 1",
    shape: "rows",
    zones: ["A", "B", "C"],
    slotsPerZone: 10,
    slotsPerCamera: 5,
  },

  // Bottom row (A) and right column (B): 20 slots, cam-01 … cam-04.
  "ntust-lot-2": {
    name: "Lot 2",
    building: "Building 3",
    shape: "l",
    zones: ["A", "B"],
    slotsPerZone: 10,
    slotsPerCamera: 5,
  },

  // Left column (A), top row (B) and right column (C): 30 slots, cam-01 … cam-06.
  "ntust-lot-3": {
    name: "Lot 3",
    building: "Building 2",
    shape: "u",
    zones: ["A", "B", "C"],
    slotsPerZone: 10,
    slotsPerCamera: 5,
  },
};

/** The lot the simulator uses when `--lot` is not given. */
export const DEFAULT_LOT_ID = Object.keys(LOTS)[0];
