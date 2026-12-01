import { Link } from "react-router";
import type { ZoneSummary } from "./summary.ts";

export function OccupancyBar({ counts }: { counts: Pick<ZoneSummary, "total" | "available" | "occupied" | "unknown"> }) {
  const pct = (n: number) => `${counts.total ? (n / counts.total) * 100 : 0}%`;
  return (
    <div className="flex h-2 overflow-hidden rounded-full bg-zinc-100" aria-hidden>
      <div className="bg-free" style={{ width: pct(counts.available) }} />
      <div className="bg-taken" style={{ width: pct(counts.occupied) }} />
      <div className="bg-unknown" style={{ width: pct(counts.unknown) }} />
    </div>
  );
}

export function ZoneCard({ zone, best }: { zone: ZoneSummary; best: boolean }) {
  return (
    <Link
      to={`/map?zone=${zone.zoneId}`}
      className="block rounded-2xl border border-zinc-200 bg-white p-4 transition hover:border-brand/40 hover:shadow-sm"
    >
      <div className="flex items-center justify-between">
        <span className="flex size-8 items-center justify-center rounded-lg bg-brand-soft text-sm font-bold text-brand">
          {zone.zoneId}
        </span>
        {best && <span className="text-[11px] font-semibold text-brand">Most free</span>}
      </div>
      <p className="mt-3 text-2xl font-bold tabular-nums">
        {zone.available}
        <span className="text-sm font-medium text-zinc-400"> / {zone.total}</span>
      </p>
      <p className="mb-3 text-xs text-zinc-500">
        free in {zone.name}
        {zone.unknown > 0 && <span className="text-zinc-400"> · {zone.unknown} no data</span>}
      </p>
      <OccupancyBar counts={zone} />
    </Link>
  );
}
