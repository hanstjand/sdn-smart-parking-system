import { Badge, type BadgeTone } from "../../components/Badge.tsx";
import { formatAgo } from "../../lib/format.ts";
import { isCameraStale, isRerouting } from "./summary.ts";
import type { DisplayStatus, LayoutSlot } from "./types.ts";
import type { Lot } from "./useLots.tsx";

const STATUS: Record<DisplayStatus, { label: string; tone: BadgeTone }> = {
  empty: { label: "Free", tone: "good" },
  occupied: { label: "Occupied", tone: "bad" },
  unknown: { label: "No data", tone: "neutral" },
};

/** Details of the selected spot, or a hint when none is selected. */
export function SpotPanel({ lot, slot, now }: { lot: Lot; slot: LayoutSlot | undefined; now: number }) {
  if (!slot) {
    return (
      <section className="rounded-[20px] border border-zinc-200 bg-white p-4 text-[13px] text-zinc-600">
        No free spot to suggest right now. Tap a spot to see its details.
      </section>
    );
  }

  const { label, tone } = STATUS[lot.statuses.get(slot.id) ?? "unknown"];
  const zone = lot.layout.zones.find((z) => z.id === slot.zoneId);
  return (
    <section className="rounded-[20px] border border-zinc-200 bg-white p-4">
      <div className="flex items-center justify-between gap-3" aria-live="polite">
        <h2 className="text-xl leading-6 font-bold">Spot {slot.id}</h2>
        <Badge tone={tone}>{label}</Badge>
      </div>
      <p className="mt-1.5 text-[13px] leading-4.5 text-zinc-600">
        {[zone?.name, `seen by ${slot.cameraId}`, ...reading(lot, slot, now)].filter(Boolean).join(" · ")}
      </p>
    </section>
  );
}

function reading({ states, cameraLastSeen }: Lot, slot: LayoutSlot, now: number): string[] {
  const state = states.get(slot.id);
  const lastSeen = cameraLastSeen.get(slot.cameraId);
  if (lastSeen === undefined) return ["no data from this camera yet"];
  if (isCameraStale(lastSeen, now)) {
    return [isRerouting(lastSeen, now) ? "camera offline, rerouting" : `camera offline, last seen ${formatAgo(lastSeen, now)}`];
  }
  // Slots are only written when they change, so the camera's heartbeat says how fresh the reading is.
  const updated = `updated ${formatAgo(lastSeen, now)}`;
  return state ? [`confidence ${state.confidence.toFixed(2)}`, updated] : ["not detected yet", updated];
}
