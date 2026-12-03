import { useState } from "react";
import { Link, useParams } from "react-router";
import { Notice } from "../components/Notice.tsx";
import { LEVELS } from "../features/parking/levels.ts";
import { ParkingMap } from "../features/parking/ParkingMap.tsx";
import { SpotPanel } from "../features/parking/SpotPanel.tsx";
import { useLots, type Lot } from "../features/parking/useLots.tsx";

export function MapPage() {
  const { lotId } = useParams();
  const { lots, error, now } = useLots();
  const lot = lots?.find((l) => l.id === lotId);

  return (
    <main className="mx-auto max-w-md px-4 pt-6 pb-10 lg:max-w-4xl">
      <header className="flex items-center gap-2.5">
        <Link
          to="/"
          aria-label="Back to parking lots"
          className="flex size-11.5 shrink-0 items-center justify-center rounded-[14px] border border-zinc-200 bg-white hover:border-zinc-300 focus-visible:outline-2 focus-visible:outline-brand"
        >
          <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14.5 6.5L9 12l5.5 5.5" />
          </svg>
        </Link>
        <div className="min-w-0 flex-1">
          {lot && <p className="text-[13px] leading-4.5 text-zinc-600">{[lot.layout.name, lot.layout.location].filter(Boolean).join(" · ")}</p>}
          <h1 className="text-xl leading-6 font-bold">Parking map</h1>
        </div>
        {lot?.summary && <FreeCount summary={lot.summary} />}
      </header>

      {error ? (
        <div className="mt-4">
          <Notice tone="error">Can't load parking data: {error}</Notice>
        </div>
      ) : lots === undefined || (lot && !lot.summary) ? (
        <div className="mt-11 h-96 animate-pulse rounded-3xl bg-zinc-200" aria-busy="true" aria-label="Loading" />
      ) : lot ? (
        <LotMap key={lot.id} lot={lot} now={now} />
      ) : (
        <div className="mt-4">
          <Notice>
            There is no parking lot <code className="font-mono">{lotId}</code>.{" "}
            <Link to="/" className="font-medium text-brand underline">
              See all parking lots
            </Link>
          </Notice>
        </div>
      )}
    </main>
  );
}

function FreeCount({ summary }: { summary: NonNullable<Lot["summary"]> }) {
  if (summary.level === "unknown") return <p className="shrink-0 text-[13px] text-zinc-600">No live data</p>;
  return (
    <p className="shrink-0 text-[13px] text-zinc-600">
      <span className={`font-bold tabular-nums ${LEVELS[summary.level].countClass}`}>{summary.available}</span> of {summary.total} free
    </p>
  );
}

function LotMap({ lot, now }: { lot: Lot; now: number }) {
  const [pickedId, setPickedId] = useState<string | null>(null);
  // Until the driver taps a spot, suggest the first free one (and the next one if it gets taken).
  const selected = lot.layout.slots.find((s) => (pickedId ? s.id === pickedId : lot.statuses.get(s.id) === "empty"));

  return (
    <>
      <div className="mt-3 mb-2.5 flex gap-4 px-1 text-[13px] leading-4.5 text-zinc-700">
        <LegendDot className="bg-free" label="Free" />
        <LegendDot className="bg-taken" label="Occupied" />
        <LegendDot className="bg-zinc-400" label="No data" />
      </div>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,28rem)_minmax(0,1fr)] lg:items-start lg:gap-6">
        <ParkingMap layout={lot.layout} statuses={lot.statuses} selectedSlotId={selected?.id} onSelectSlot={setPickedId} />
        <SpotPanel lot={lot} slot={selected} now={now} />
      </div>
    </>
  );
}

function LegendDot({ className, label }: { className: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`size-2.5 rounded-[3px] ${className}`} />
      {label}
    </span>
  );
}
