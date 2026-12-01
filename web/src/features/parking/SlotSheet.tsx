import { BottomSheet } from "../../components/BottomSheet.tsx";
import { formatAgo, formatClock } from "../../lib/format.ts";
import type { DisplayStatus, LayoutSlot, SlotState } from "./types.ts";

const STATUS: Record<DisplayStatus, { label: string; className: string }> = {
  empty: { label: "Available", className: "bg-free text-white" },
  occupied: { label: "Occupied", className: "bg-taken text-white" },
  unknown: { label: "No current data", className: "bg-unknown text-white" },
};

interface SlotSheetProps {
  slot: LayoutSlot | null;
  zoneName: string;
  status: DisplayStatus;
  state: SlotState | undefined;
  now: number;
  onClose: () => void;
}

export function SlotSheet({ slot, zoneName, status, state, now, onClose }: SlotSheetProps) {
  const { label, className } = STATUS[status];
  return (
    <BottomSheet open={slot !== null} title={slot ? `Slot ${slot.id}` : ""} onClose={onClose}>
      {slot && (
        <>
          <p className={`mb-4 rounded-xl px-4 py-3 text-center text-base font-semibold ${className}`}>{label}</p>
          {status === "unknown" && (
            <p className="mb-4 text-sm text-zinc-600">
              {state
                ? `Camera ${slot.cameraId} has stopped reporting. Last known status: ${state.status === "empty" ? "available" : "occupied"}.`
                : "This slot has not been reported by any camera yet."}
            </p>
          )}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            <Row term="Zone" value={zoneName} />
            <Row term="Camera" value={slot.cameraId} />
            <Row term="Detection confidence" value={state ? `${Math.round(state.confidence * 100)}%` : "—"} />
            <Row
              term="Status since"
              value={state?.updatedAt ? `${formatClock(state.updatedAt)} (${formatAgo(state.updatedAt, now)})` : "—"}
            />
          </dl>
        </>
      )}
    </BottomSheet>
  );
}

function Row({ term, value }: { term: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{term}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}
