import type { DisplayStatus, Layout, LayoutSlot, SlotState } from "./types.ts";

/** A camera that has not reported for this long is treated as offline. */
export const STALE_AFTER_MS = 30_000;

/** Below this share of free slots the lot is "almost full". */
export const ALMOST_FULL_RATIO = 0.1;

export type AvailabilityLevel = "available" | "almost-full" | "full" | "unknown";

export interface Counts {
  total: number;
  available: number;
  occupied: number;
  unknown: number;
}

export interface ZoneSummary extends Counts {
  zoneId: string;
  name: string;
}

export interface LotSummary extends Counts {
  level: AvailabilityLevel;
  zones: ZoneSummary[];
  staleCameras: string[];
  /** Most recent time any camera reported, or null if none ever did. */
  lastUpdated: number | null;
}

export function isCameraStale(lastSeen: number | undefined, now: number): boolean {
  return lastSeen === undefined || now - lastSeen > STALE_AFTER_MS;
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

export function availabilityLevel(counts: Counts): AvailabilityLevel {
  if (counts.total === 0 || counts.unknown === counts.total) return "unknown";
  if (counts.available === 0) return "full";
  if (counts.available / counts.total < ALMOST_FULL_RATIO) return "almost-full";
  return "available";
}

function emptyCounts(): Counts {
  return { total: 0, available: 0, occupied: 0, unknown: 0 };
}

function addStatus(counts: Counts, status: DisplayStatus) {
  counts.total++;
  if (status === "empty") counts.available++;
  else if (status === "occupied") counts.occupied++;
  else counts.unknown++;
}

export function summarize(
  layout: Layout,
  statuses: ReadonlyMap<string, DisplayStatus>,
  cameraLastSeen: ReadonlyMap<string, number>,
  now: number,
): LotSummary {
  const lot = emptyCounts();
  const zones = new Map<string, ZoneSummary>(
    layout.zones.map((z) => [z.id, { zoneId: z.id, name: z.name, ...emptyCounts() }]),
  );
  const cameras = new Set<string>();

  for (const slot of layout.slots) {
    const status = statuses.get(slot.id) ?? "unknown";
    addStatus(lot, status);
    const zone = zones.get(slot.zoneId);
    if (zone) addStatus(zone, status);
    cameras.add(slot.cameraId);
  }

  const staleCameras = [...cameras].filter((c) => isCameraStale(cameraLastSeen.get(c), now)).sort();
  const seen = [...cameraLastSeen.values()];

  return {
    ...lot,
    level: availabilityLevel(lot),
    zones: [...zones.values()],
    staleCameras,
    lastUpdated: seen.length ? Math.max(...seen) : null,
  };
}

/** The zone with the most free slots (first one wins a tie), or null if nothing is free. */
export function bestZone(zones: readonly ZoneSummary[]): ZoneSummary | null {
  let best: ZoneSummary | null = null;
  for (const z of zones) {
    if (z.available > 0 && (!best || z.available > best.available)) best = z;
  }
  return best;
}
