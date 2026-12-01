import type { SlotStatus } from "../../src/features/parking/types.ts";

/** Share of slots occupied at the start of each hour (index 0–23): a weekday campus lot. */
const DAILY_CURVE = [
  0.08, 0.06, 0.05, 0.05, 0.05, 0.08, 0.15, 0.35, 0.65, 0.85, 0.92, 0.95,
  0.97, 0.95, 0.92, 0.9, 0.82, 0.65, 0.45, 0.35, 0.28, 0.2, 0.14, 0.1,
];

/** Target occupancy for the local time in `timeZone`, interpolated between hours. */
export function dailyOccupancy(date: Date, timeZone: string): number {
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone, hour: "numeric", minute: "numeric", hourCycle: "h23" }).formatToParts(date);
  const hour = Number(parts.find((p) => p.type === "hour")?.value);
  const minute = Number(parts.find((p) => p.type === "minute")?.value);
  const from = DAILY_CURVE[hour];
  const to = DAILY_CURVE[(hour + 1) % 24];
  return from + ((to - from) * minute) / 60;
}

/**
 * One tick of a per-slot two-state Markov chain whose long-run occupancy is `target`.
 * Near 50% occupancy about `rate` of the slots change per tick; fewer when nearly empty or full.
 */
export function nextStatus(current: SlotStatus, target: number, rate: number, random: () => number = Math.random): SlotStatus {
  const p = 2 * rate;
  if (current === "empty") return random() < p * target ? "occupied" : "empty";
  return random() < p * (1 - target) ? "empty" : "occupied";
}
