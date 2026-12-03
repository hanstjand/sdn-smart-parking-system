import { memo } from "react";
import type { DisplayStatus, Layout, LayoutSlot, Point, Zone } from "./types.ts";

const SLOT_FILL: Record<DisplayStatus, string> = {
  empty: "var(--color-free)",
  occupied: "var(--color-taken)",
  unknown: "var(--color-unknown)",
};

const STATUS_LABEL: Record<DisplayStatus, string> = { empty: "free", occupied: "occupied", unknown: "no data" };

/** Gap between a slot's cell and its coloured rectangle, in layout units. */
const INSET = 1.25;

const toPoints = (points: Point[]) => points.map((p) => `${p.x},${p.y}`).join(" ");

interface ParkingMapProps {
  layout: Layout;
  statuses: ReadonlyMap<string, DisplayStatus>;
  selectedSlotId: string | undefined;
  onSelectSlot: (id: string) => void;
}

/** Schematic top-down plan drawn purely from `layout`, so any lot renders without code changes. */
export function ParkingMap({ layout, statuses, selectedSlotId, onSelectSlot }: ParkingMapProps) {
  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      role="group"
      aria-label={`${layout.name} map`}
      className="block h-auto max-h-full w-full rounded-3xl bg-curb select-none"
    >
      <MapBackground layout={layout} />
      {layout.slots.map((slot) => (
        <Slot
          key={slot.id}
          slot={slot}
          status={statuses.get(slot.id) ?? "unknown"}
          selected={slot.id === selectedSlotId}
          onSelect={onSelectSlot}
        />
      ))}
    </svg>
  );
}

const MapBackground = memo(function MapBackground({ layout }: { layout: Layout }) {
  return (
    <>
      {layout.lanes?.map((lane, i) => (
        <polyline
          key={i}
          points={toPoints(lane.points)}
          fill="none"
          stroke="var(--color-lane)"
          strokeWidth={1.5}
          strokeDasharray="5 4"
        />
      ))}
      {layout.buildings?.map((b) => (
        <g key={b.name}>
          <polygon
            points={toPoints(b.outline)}
            fill="var(--color-building)"
            stroke="var(--color-building-edge)"
            strokeWidth={3}
            strokeLinejoin="round"
          />
          <text x={b.label.x} y={b.label.y} dy="0.35em" textAnchor="middle" fontSize={12} fontWeight={700} fill="#fff">
            {b.name}
          </text>
        </g>
      ))}
      {layout.zones.map((zone) =>
        zone.compact ? (
          <text key={zone.id} x={zone.label.x} y={zone.label.y} dy="0.35em" textAnchor="middle" fontSize={11} fontWeight={700} fill="#fff">
            {zone.id}
          </text>
        ) : (
          <ZoneHeading key={zone.id} zone={zone} slots={layout.slots.filter((s) => s.zoneId === zone.id)} />
        ),
      )}
      {layout.entrances.map((e) => (
        <text key={e.label} x={e.x} y={e.y} dy="0.35em" textAnchor="middle" fontSize={11} fontWeight={600} fill="#fff">
          {e.label}
        </text>
      ))}
    </>
  );
});

function ZoneHeading({ zone, slots }: { zone: Zone; slots: LayoutSlot[] }) {
  const cameras = [...Map.groupBy(slots, (s) => s.cameraId)].map(
    ([camera, seen]) => `${camera} (${seen[0].id}–${seen.at(-1)!.id.slice(zone.id.length)})`,
  );
  return (
    <>
      <rect x={zone.x - 4.5} y={zone.y - 4.5} width={zone.w + 9} height={zone.h + 9} rx={7} fill="var(--color-plate)" />
      <text x={zone.label.x} y={zone.label.y} fontSize={13} fontWeight={700} fill="#fff">
        {zone.name}
      </text>
      <text x={zone.x + zone.w + 2.5} y={zone.label.y} textAnchor="end" fontSize={11} fill="var(--color-caption)">
        {cameras.join(" · ")}
      </text>
    </>
  );
}

interface SlotProps {
  slot: LayoutSlot;
  status: DisplayStatus;
  selected: boolean;
  onSelect: (id: string) => void;
}

const Slot = memo(function Slot({ slot, status, selected, onSelect }: SlotProps) {
  const centerX = slot.x + slot.w / 2;
  // Deep bays carry their number at the open end, shallow ones in the middle.
  const textY = slot.h >= 50 ? slot.y + slot.h - 11 : slot.y + slot.h / 2;

  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={`Spot ${slot.id}, ${STATUS_LABEL[status]}`}
      aria-pressed={selected}
      className="group cursor-pointer outline-none"
      onClick={() => onSelect(slot.id)}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault(); // Space would scroll the page
        onSelect(slot.id);
      }}
    >
      {/* Invisible full cell, so the gaps between slots are tappable too */}
      <rect x={slot.x} y={slot.y} width={slot.w} height={slot.h} fill="transparent" />
      <rect
        x={slot.x + INSET}
        y={slot.y + INSET}
        width={slot.w - INSET * 2}
        height={slot.h - INSET * 2}
        rx={3.5}
        fill={SLOT_FILL[status]}
        strokeWidth={2.5}
        className={selected ? "stroke-white" : "group-focus-visible:stroke-amber-300"}
      />
      <text x={centerX} y={textY} dy="0.35em" textAnchor="middle" fontSize={9.5} fontWeight={700} fill="#fff" pointerEvents="none">
        {slot.id.slice(slot.zoneId.length)}
      </text>
    </g>
  );
});
