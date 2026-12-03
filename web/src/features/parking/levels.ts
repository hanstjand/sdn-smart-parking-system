import type { BadgeTone } from "../../components/Badge.tsx";
import type { AvailabilityLevel } from "./summary.ts";

/** How each availability level looks: the badge in the lot list and the colour of the free count. */
export const LEVELS: Record<AvailabilityLevel, { label: string; tone: BadgeTone; countClass: string }> = {
  available: { label: "Available", tone: "good", countClass: "text-brand" },
  "almost-full": { label: "Almost full", tone: "warn", countClass: "text-amber-700" },
  full: { label: "Full", tone: "bad", countClass: "text-taken" },
  partial: { label: "Partial data", tone: "neutral", countClass: "text-brand" },
  unknown: { label: "No data", tone: "neutral", countClass: "text-zinc-500" },
};
