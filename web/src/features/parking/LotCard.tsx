import { Link } from "react-router";
import { Badge } from "../../components/Badge.tsx";
import { formatAgo } from "../../lib/format.ts";
import { LEVELS } from "./levels.ts";
import type { Counts, LotSummary } from "./summary.ts";
import type { Layout } from "./types.ts";
import type { Lot } from "./useLots.tsx";

export function LotCard({ lot, recommended, now }: { lot: Lot; recommended: boolean; now: number }) {
  const { layout, summary } = lot;
  const level = summary && LEVELS[summary.level];

  return (
    <Link
      to={`/${lot.id}`}
      className="block rounded-[20px] border border-zinc-200 bg-white p-4 transition hover:border-zinc-300 hover:shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
    >
      {/* The badge is taller than the title; -mb-1 keeps it from pushing the description down */}
      <div className="flex items-start justify-between gap-3 *:last:-mb-1">
        <h3 className="min-w-0 text-base leading-5 font-bold">{[layout.name, layout.building].filter(Boolean).join(" · ")}</h3>
        {recommended ? <Badge tone="good">Recommended</Badge> : level && <Badge tone={level.tone}>{level.label}</Badge>}
      </div>
      <p className="text-[13px] leading-4.5 text-zinc-600">{describe(layout)}</p>

      {summary && level ? (
        <>
          <div className="mt-2 flex items-center gap-2.5">
            <span className={`text-[28px] leading-8 font-bold ${level.countClass}`}>
              {summary.level === "unknown" ? "–" : summary.available}
            </span>
            <span className="shrink-0 text-[13px] text-zinc-600">
              free{summary.level === "partial" && ` · ${summary.unknown} unknown`}
            </span>
            <OccupancyBar counts={summary} />
          </div>
          <CameraStatus summary={summary} now={now} />
        </>
      ) : (
        <div className="mt-2 h-14 animate-pulse rounded-xl bg-zinc-100" aria-busy="true" aria-label="Loading" />
      )}
    </Link>
  );
}

/** "3 rows · zones A–C · 30 spots" */
function describe({ shape, zones, slots }: Layout): string {
  const ids = zones.map((z) => z.id);
  const zoneText = ids.length > 1 ? `zones ${ids[0]}–${ids.at(-1)}` : `zone ${ids[0]}`;
  return [shape, zoneText, `${slots.length} spots`].filter(Boolean).join(" · ");
}

function OccupancyBar({ counts }: { counts: Counts }) {
  return (
    <div className="flex h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-zinc-100" aria-hidden>
      <div className="bg-free" style={{ flexGrow: counts.available }} />
      <div className="bg-taken" style={{ flexGrow: counts.occupied }} />
      <div className="bg-zinc-400" style={{ flexGrow: counts.unknown }} />
    </div>
  );
}

function CameraStatus({ summary, now }: { summary: LotSummary; now: number }) {
  const { cameraCount, offlineCameras, rerouting, lastUpdated } = summary;
  const offline = offlineCameras.length;
  const updated = lastUpdated === null ? null : formatAgo(lastUpdated, now);

  let text: string;
  if (offline === 0) text = `Live · ${cameraCount} of ${cameraCount} cameras · updated ${updated}`;
  else if (offline === cameraCount) text = updated ? `All cameras offline · last update ${updated}` : "Waiting for camera data";
  else text = `${offline} camera${offline > 1 ? "s" : ""} offline (${offlineCameras.join(", ")})${rerouting ? " · rerouting" : ""}`;

  return (
    <p className={`mt-1.5 flex items-baseline gap-2 text-[13px] leading-4.5 ${offline ? "text-amber-800" : "text-zinc-600"}`}>
      <span className={`size-2 shrink-0 rounded-full ${offline ? "bg-warn" : "bg-free"}`} />
      {text}
    </p>
  );
}
