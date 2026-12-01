import type { AvailabilityLevel } from "../features/parking/summary.ts";

const STYLES: Record<AvailabilityLevel, { label: string; className: string }> = {
  available: { label: "Available", className: "bg-free/10 text-free" },
  "almost-full": { label: "Almost full", className: "bg-warn/10 text-warn" },
  full: { label: "Full", className: "bg-taken/10 text-taken" },
  unknown: { label: "No data", className: "bg-zinc-200 text-zinc-600" },
};

export function StatusBadge({ level }: { level: AvailabilityLevel }) {
  const { label, className } = STYLES[level];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${className}`}>
      <span className="size-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}
