import { useNavigate } from "react-router";
import { StatusBadge } from "../components/StatusBadge.tsx";
import { formatAgo, formatClock } from "../lib/format.ts";
import { bestZone } from "../features/parking/summary.ts";
import { useParking } from "../features/parking/useParking.tsx";
import { OccupancyBar, ZoneCard } from "../features/parking/ZoneCard.tsx";
import { DataGate, StaleBanner } from "../features/parking/DataGate.tsx";
import { LotSwitcher } from "../features/parking/LotSwitcher.tsx";

export function HomePage() {
  const { summary, now } = useParking();
  const navigate = useNavigate();
  const best = summary ? bestZone(summary.zones) : null;

  return (
    <main className="mx-auto max-w-3xl px-4 pt-6 pb-24">
      <header className="mb-5 flex items-center gap-3">
        <img src="/icon.svg" alt="" className="size-10" />
        <div>
          <h1 className="text-xl font-bold leading-tight">ParkSmart</h1>
          <LotSwitcher className="text-sm text-zinc-500" />
        </div>
      </header>

      <DataGate>
        {summary && (
          <div className="space-y-4">
            <StaleBanner summary={summary} />

            <section className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-zinc-200">
              <div className="flex items-start justify-between">
                <h2 className="text-sm font-medium text-zinc-500">Available spots</h2>
                <StatusBadge level={summary.level} />
              </div>
              <p className="mt-1 text-6xl font-bold tracking-tight tabular-nums text-brand">
                {summary.available}
                <span className="text-xl font-medium text-zinc-400"> / {summary.total}</span>
              </p>
              <div className="mt-4">
                <OccupancyBar counts={summary} />
              </div>
              <dl className="mt-3 flex gap-5 text-sm text-zinc-600">
                <Legend color="bg-free" label="Free" value={summary.available} />
                <Legend color="bg-taken" label="Occupied" value={summary.occupied} />
                {summary.unknown > 0 && <Legend color="bg-unknown" label="No data" value={summary.unknown} />}
              </dl>
              <button
                disabled={!best}
                onClick={() => best && navigate(`map?zone=${best.zoneId}`)}
                className="mt-5 w-full rounded-2xl bg-brand py-3.5 font-semibold text-white transition hover:bg-brand/90 disabled:bg-zinc-300"
              >
                {best ? `Find a spot · ${best.name} has ${best.available} free` : "No free spots right now"}
              </button>
            </section>

            <section>
              <h2 className="mb-3 text-sm font-semibold text-zinc-700">Zones</h2>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {summary.zones.map((zone) => (
                  <ZoneCard key={zone.zoneId} zone={zone} best={zone.zoneId === best?.zoneId} />
                ))}
              </div>
            </section>

            <p className="flex items-center justify-center gap-2 text-xs text-zinc-500">
              <span className={`size-2 rounded-full ${summary.staleCameras.length ? "bg-warn" : "animate-pulse bg-free"}`} />
              {summary.lastUpdated
                ? `Live · updated ${formatClock(summary.lastUpdated)} (${formatAgo(summary.lastUpdated, now)})`
                : "Waiting for camera data…"}
            </p>
          </div>
        )}
      </DataGate>
    </main>
  );
}

function Legend({ color, label, value }: { color: string; label: string; value: number }) {
  return (
    <div className="flex items-center gap-1.5">
      <span className={`size-2.5 rounded-sm ${color}`} />
      <dt>{label}</dt>
      <dd className="font-semibold tabular-nums text-zinc-900">{value}</dd>
    </div>
  );
}
