import type { LotConfig } from "./lib/build-layout.ts";

// Edit this to resize the parking lot, then run `npm run seed`. The app needs no changes.
//
// Each island is two rows of slots back to back; the first row opens to the aisle
// above it, the second to the aisle below. Every row is one zone.
// Default: 3 islands × 2 rows × 20 slots = 120 slots, 5 slots per camera = 24 cameras.
export const LOT_CONFIG: LotConfig = {
  name: "NTUST Smart Parking",
  islands: [
    ["A", "B"],
    ["C", "D"],
    ["E", "F"],
  ],
  slotsPerRow: 20,
  slotsPerCamera: 5,
};
