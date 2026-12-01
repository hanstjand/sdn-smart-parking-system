import { memo } from "react";
import type { Aisle, Direction, DisplayStatus, Layout, LayoutSlot } from "./types.ts";

const SLOT_FILL: Record<DisplayStatus, string> = {
  empty: "var(--color-free)",
  occupied: "var(--color-taken)",
  unknown: "var(--color-unknown)",
};

const STATUS_LABEL: Record<DisplayStatus, string> = { empty: "available", occupied: "occupied", unknown: "no data" };

const ROTATION: Record<Direction, number> = { e: 0, s: 90, w: 180, n: -90 };

/** Space between direction arrows along an aisle, in layout units. */
const ARROW_SPACING = 170;

interface ParkingMapProps {
  layout: Layout;
  statuses: ReadonlyMap<string, DisplayStatus>;
  focusZone: string | null;
  selectedSlotId: string | null;
  onSelectSlot: (id: string) => void;
}

/** Schematic top-down plan drawn purely from `layout`, so any lot size renders without code changes. */
export const ParkingMap = memo(function ParkingMap({ layout, statuses, focusZone, selectedSlotId, onSelectSlot }: ParkingMapProps) {
  const slotsByZone = Map.groupBy(layout.slots, (s) => s.zoneId);

  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      width="100%"
      height="100%"
      role="group"
      aria-label={`${layout.name} map`}
      className="select-none"
    >
      <rect width={layout.width} height={layout.height} rx={10} fill="var(--color-curb)" />
      {layout.aisles.map((aisle, i) => (
        <AisleShape key={i} aisle={aisle} />
      ))}

      {layout.zones.map((zone) => (
        <g key={zone.id} id={`zone-${zone.id}`} opacity={focusZone && focusZone !== zone.id ? 0.35 : 1}>
          <rect x={zone.x} y={zone.y} width={zone.w} height={zone.h} fill="var(--color-curb)" />
          <text x={zone.label.x} y={zone.label.y} fontSize={11} fontWeight={700} fill="var(--color-marking)">
            {zone.name}
          </text>
          {(slotsByZone.get(zone.id) ?? []).map((slot) => (
            <Slot
              key={slot.id}
              slot={slot}
              status={statuses.get(slot.id) ?? "unknown"}
              selected={slot.id === selectedSlotId}
              onSelect={onSelectSlot}
            />
          ))}
        </g>
      ))}

      {layout.entrances.map((e) => (
        <g key={e.label} transform={`translate(${e.x} ${e.y - 14})`}>
          <rect x={-20} y={-9} width={40} height={18} rx={9} fill={e.kind === "in" ? "var(--color-brand)" : "#18181b"} />
          <text textAnchor="middle" dy={3.5} fontSize={10} fontWeight={700} fill="#fff">
            {e.label}
          </text>
        </g>
      ))}
    </svg>
  );
});

function AisleShape({ aisle }: { aisle: Aisle }) {
  const horizontal = aisle.dir === "e" || aisle.dir === "w";
  const length = horizontal ? aisle.w : aisle.h;
  const count = Math.max(1, Math.floor(length / ARROW_SPACING));
  const arrows = Array.from({ length: count }, (_, i) => {
    const along = ((i + 0.5) * length) / count;
    return horizontal ? [aisle.x + along, aisle.y + aisle.h / 2] : [aisle.x + aisle.w / 2, aisle.y + along];
  });

  return (
    <>
      <rect x={aisle.x} y={aisle.y} width={aisle.w} height={aisle.h} fill="var(--color-asphalt)" />
      {arrows.map(([x, y], i) => (
        <path
          key={i}
          d="M-9 0H7M2-5l5 5-5 5"
          transform={`translate(${x} ${y}) rotate(${ROTATION[aisle.dir]})`}
          fill="none"
          stroke="var(--color-marking)"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity={0.55}
        />
      ))}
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
  const inset = 1.5;
  // Wheel stop sits at the back of the bay, opposite the side the slot opens to.
  const stopY = slot.facing === "n" ? slot.y + slot.h - 7 : slot.y + 4.5;

  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={`Slot ${slot.id}, ${STATUS_LABEL[status]}`}
      className="cursor-pointer outline-none focus-visible:[&>rect:first-child]:stroke-white"
      onClick={() => onSelect(slot.id)}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(slot.id)}
    >
      <rect
        x={slot.x + inset}
        y={slot.y + inset}
        width={slot.w - inset * 2}
        height={slot.h - inset * 2}
        rx={3}
        fill={SLOT_FILL[status]}
        stroke={selected ? "#fff" : "none"}
        strokeWidth={2}
      />
      <rect x={slot.x + 5} y={stopY} width={slot.w - 10} height={2.5} rx={1} fill="#000" opacity={0.25} />
      <text
        x={slot.x + slot.w / 2}
        y={slot.y + slot.h / 2 + 2.5}
        textAnchor="middle"
        fontSize={7}
        fontWeight={600}
        fill="#fff"
        pointerEvents="none"
      >
        {slot.id}
      </text>
    </g>
  );
});
