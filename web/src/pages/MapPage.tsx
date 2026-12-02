import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { TransformComponent, TransformWrapper, type ReactZoomPanPinchRef } from "react-zoom-pan-pinch";
import { DataGate, StaleBanner } from "../features/parking/DataGate.tsx";
import { LotSwitcher } from "../features/parking/LotSwitcher.tsx";
import { ParkingMap } from "../features/parking/ParkingMap.tsx";
import { SlotSheet } from "../features/parking/SlotSheet.tsx";
import { bestZone } from "../features/parking/summary.ts";
import { useParking } from "../features/parking/useParking.tsx";

export function MapPage() {
  const { layout, statuses, states, summary, now } = useParking();
  const [params, setParams] = useSearchParams();
  const zone = params.get("zone");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const zoom = useRef<ReactZoomPanPinchRef>(null);
  const hasLayout = Boolean(layout);

  const setZone = (id: string | null) => setParams(id ? { zone: id } : {}, { replace: true });

  // Zoom to the chosen zone (or back out to the whole lot) whenever it changes.
  useEffect(() => {
    if (!hasLayout) return;
    const t = setTimeout(() => {
      if (zone) void zoom.current?.zoomToElement(`zone-${zone}`, { maxScale: 4, animationTime: 400 });
      else void zoom.current?.resetTransform(400);
    }, 50);
    return () => clearTimeout(t);
  }, [zone, hasLayout]);

  const selected = layout?.slots.find((s) => s.id === selectedId) ?? null;
  const best = summary ? bestZone(summary.zones) : null;

  return (
    <main className="mx-auto flex h-dvh max-w-5xl flex-col px-3 pt-4 pb-[calc(4.5rem+env(safe-area-inset-bottom))]">
      <header className="mb-3 px-1">
        <div className="flex items-baseline justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-xl font-bold">Parking map</h1>
            <LotSwitcher className="text-sm text-zinc-500" />
          </div>
          {summary && (
            <p className="text-sm text-zinc-500">
              <span className="font-semibold text-brand tabular-nums">{summary.available}</span> of {summary.total} free
            </p>
          )}
        </div>
        <div className="mt-2 flex gap-4 text-xs text-zinc-600">
          <LegendDot className="bg-free" label="Available" />
          <LegendDot className="bg-taken" label="Occupied" />
          <LegendDot className="bg-unknown" label="No data" />
        </div>
      </header>

      <DataGate>
        {layout && summary && (
          <>
            <div className="-mx-3 mb-3 flex gap-2 overflow-x-auto px-3 pb-1" role="tablist" aria-label="Zones">
              <ZoneChip active={!zone} onClick={() => setZone(null)} label="All" />
              {summary.zones.map((z) => (
                <ZoneChip
                  key={z.zoneId}
                  active={zone === z.zoneId}
                  onClick={() => setZone(zone === z.zoneId ? null : z.zoneId)}
                  label={z.zoneId}
                  free={z.available}
                />
              ))}
            </div>

            <div className="mb-3 empty:hidden">
              <StaleBanner summary={summary} />
            </div>

            <div className="relative min-h-0 flex-1 overflow-hidden rounded-3xl bg-curb">
              <TransformWrapper ref={zoom} minScale={1} maxScale={6} doubleClick={{ mode: "zoomIn" }} centerOnInit>
                <TransformComponent wrapperStyle={{ width: "100%", height: "100%" }} contentStyle={{ width: "100%", height: "100%" }}>
                  <ParkingMap
                    layout={layout}
                    statuses={statuses}
                    focusZone={zone}
                    selectedSlotId={selectedId}
                    onSelectSlot={setSelectedId}
                  />
                </TransformComponent>
              </TransformWrapper>

              <div className="absolute right-3 bottom-3 flex flex-col overflow-hidden rounded-xl bg-white shadow-md">
                <MapButton label="Zoom in" onClick={() => zoom.current?.zoomIn()} d="M12 5v14M5 12h14" />
                <MapButton label="Zoom out" onClick={() => zoom.current?.zoomOut()} d="M5 12h14" />
                <MapButton label="Show whole lot" onClick={() => setZone(null)} d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />
              </div>

              <button
                disabled={!best}
                onClick={() => best && setZone(best.zoneId)}
                className="absolute bottom-3 left-3 rounded-xl bg-brand px-4 py-2.5 text-sm font-semibold text-white shadow-md disabled:bg-zinc-400"
              >
                {best ? "Find a spot" : "Lot full"}
              </button>
            </div>

            <SlotSheet
              slot={selected}
              zoneName={layout.zones.find((z) => z.id === selected?.zoneId)?.name ?? ""}
              status={(selected && statuses.get(selected.id)) || "unknown"}
              state={selected ? states.get(selected.id) : undefined}
              now={now}
              onClose={() => setSelectedId(null)}
            />
          </>
        )}
      </DataGate>
    </main>
  );
}

function LegendDot({ className, label }: { className: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`size-2.5 rounded-sm ${className}`} />
      {label}
    </span>
  );
}

function ZoneChip({ active, onClick, label, free }: { active: boolean; onClick: () => void; label: string; free?: number }) {
  return (
    <button
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={`shrink-0 rounded-full border px-3.5 py-1.5 text-sm font-medium transition ${
        active ? "border-brand bg-brand text-white" : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
      }`}
    >
      {label}
      {free !== undefined && <span className={`ml-1.5 tabular-nums ${active ? "text-white/80" : "text-free"}`}>{free}</span>}
    </button>
  );
}

function MapButton({ label, onClick, d }: { label: string; onClick: () => void; d: string }) {
  return (
    <button aria-label={label} title={label} onClick={onClick} className="p-2.5 text-zinc-700 hover:bg-zinc-100">
      <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d={d} />
      </svg>
    </button>
  );
}
