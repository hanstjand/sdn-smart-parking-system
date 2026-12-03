import type { DisplayStatus, Layout, LayoutSlot, SlotState } from "./types.ts";

/** A camera that has not reported for this long is treated as offline. */
export const STALE_AFTER_MS = 30_000;

/** A camera that went quiet this recently is probably waiting for the SDN controller to find a new path. */
export const REROUTING_FOR_MS = 120_000;

/** At or below this share of free slots the lot is "almost full". */
export const ALMOST_FULL_RATIO = 0.2;

/** `partial` = some slots have no data, so the number of free slots is a lower bound. */
export type AvailabilityLevel = "available" | "almost-full" | "full" | "partial" | "unknown";

export interface Counts {
  total: number;
  available: number;
  occupied: number;
  unknown: number;
}

export interface LotSummary extends Counts {
  level: AvailabilityLevel;
  cameraCount: number;
  offlineCameras: string[];
  /** Every offline camera went quiet only recently. */
  rerouting: boolean;
  /** Most recent time any camera reported, or null if none ever did. */
  lastUpdated: number | null;
}

export function isCameraStale(lastSeen: number | undefined, now: number): boolean {
  return lastSeen === undefined || now - lastSeen > STALE_AFTER_MS;
}

export function isRerouting(lastSeen: number | undefined, now: number): boolean {
  return lastSeen !== undefined && isCameraStale(lastSeen, now) && now - lastSeen <= REROUTING_FOR_MS;
}

export function resolveStatus(
  slot: LayoutSlot,
  state: SlotState | undefined,
  cameraLastSeen: ReadonlyMap<string, number>,
  now: number,
): DisplayStatus {
  if (!state || isCameraStale(cameraLastSeen.get(slot.cameraId), now)) return "unknown";
  return state.status;
}

export function availabilityLevel({ total, available, unknown }: Counts): AvailabilityLevel {
  if (unknown === total) return "unknown";
  if (unknown > 0) return "partial";
  if (available === 0) return "full";
  return available / total <= ALMOST_FULL_RATIO ? "almost-full" : "available";
}

export function summarize(
  layout: Layout,
  statuses: ReadonlyMap<string, DisplayStatus>,
  cameraLastSeen: ReadonlyMap<string, number>,
  now: number,
): LotSummary {
  const counts: Counts = { total: layout.slots.length, available: 0, occupied: 0, unknown: 0 };
  for (const slot of layout.slots) {
    const status = statuses.get(slot.id) ?? "unknown";
    if (status === "empty") counts.available++;
    else if (status === "occupied") counts.occupied++;
    else counts.unknown++;
  }

  const cameras = [...new Set(layout.slots.map((s) => s.cameraId))].sort();
  const offlineCameras = cameras.filter((c) => isCameraStale(cameraLastSeen.get(c), now));
  const seen = cameras.flatMap((c) => cameraLastSeen.get(c) ?? []);

  return {
    ...counts,
    level: availabilityLevel(counts),
    cameraCount: cameras.length,
    offlineCameras,
    rerouting: offlineCameras.length > 0 && offlineCameras.every((c) => isRerouting(cameraLastSeen.get(c), now)),
    lastUpdated: seen.length ? Math.max(...seen) : null,
  };
}

/**
 * Id of the lot to send a driver to: the most free slots among lots that have complete data
 * and are not almost full (first one wins a tie). Null if no lot qualifies.
 */
export function recommendedLot(lots: readonly { id: string; summary: LotSummary | null }[]): string | null {
  let best: { id: string; available: number } | null = null;
  for (const { id, summary } of lots) {
    if (summary?.level !== "available") continue;
    if (!best || summary.available > best.available) best = { id, available: summary.available };
  }
  return best?.id ?? null;
}
