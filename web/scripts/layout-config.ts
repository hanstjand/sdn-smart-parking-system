import type { LotConfig } from "./lib/build-layout.ts";

// One entry per parking lot. The key is the lot id: it becomes the Firestore path
// `lots/{lotId}` and the app URL `/{lotId}`, so use lowercase letters, digits and dashes.
// Add or edit a lot here, then run `npm run seed`. The app needs no changes.
//
// Each island is one row of slots, or two rows back to back (the first row opens to the
// aisle above it, the second to the aisle below). Every row is one zone. Slot ids (A01)
// and camera ids (cam-01) only need to be unique within their own lot.
export const LOTS: Record<string, LotConfig> = {
  // Matches the Unity scene: zones A, B, C × 10 slots = 30 slots, 5 slots per camera = 6 cameras
  // (cam-01 … cam-06 = CAM-A1, CAM-A2, CAM-B1, CAM-B2, CAM-C1, CAM-C2). As in Unity, each zone is
  // its own row with an aisle between rows; cameras sit at the back (north) and cars enter from the south.
  "ntust-main": {
    name: "NTUST Smart Parking",
    islands: [["A"], ["B"], ["C"]],
    singleRowFacing: "s",
    bottomAisleDir: "w", // as in Unity, the bottom aisle runs right to left
    slotsPerRow: 10,
    slotsPerCamera: 5,
  },

  // Example of a second lot (uncomment, adjust, run `npm run seed`):
  // "ntust-library": {
  //   name: "NTUST Library Parking",
  //   islands: [["A", "B"]],
  //   slotsPerRow: 8,
  //   slotsPerCamera: 4,
  // },
};

/** The lot the simulator uses when `--lot` is not given. */
export const DEFAULT_LOT_ID = Object.keys(LOTS)[0];
