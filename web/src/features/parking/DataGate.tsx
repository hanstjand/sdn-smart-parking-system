import type { ReactNode } from "react";
import { Link } from "react-router";
import { Notice } from "../../components/Notice.tsx";
import type { LotSummary } from "./summary.ts";
import { useParking } from "./useParking.tsx";

/** Shows loading / error / not-seeded states, and the page only once the layout is available. */
export function DataGate({ children }: { children: ReactNode }) {
  const { lotId, lots, layout, error } = useParking();

  if (error) return <Notice tone="error">Can't load parking data: {error}</Notice>;
  if (layout === undefined) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Loading">
        <div className="h-52 animate-pulse rounded-3xl bg-zinc-200" />
        <div className="h-28 animate-pulse rounded-2xl bg-zinc-200" />
      </div>
    );
  }
  if (layout === null) {
    return (
      <Notice>
        <p>
          No parking lot <code className="font-mono">{lotId}</code>. Add it to{" "}
          <code className="font-mono">web/scripts/layout-config.ts</code> and run <code className="font-mono">npm run seed</code>.
        </p>
        {lots.length > 0 && (
          <p className="mt-2">
            Available:{" "}
            {lots.map((l, i) => (
              <span key={l.id}>
                {i > 0 && ", "}
                <Link to={`/${l.id}`} className="font-medium text-brand underline">
                  {l.layout.name}
                </Link>
              </span>
            ))}
          </p>
        )}
      </Notice>
    );
  }
  return children;
}

export function StaleBanner({ summary }: { summary: LotSummary }) {
  const count = summary.staleCameras.length;
  if (count === 0 || summary.unknown === summary.total) return null;
  return (
    <Notice tone="warn">
      <strong>Data delayed.</strong> {count} camera{count > 1 ? "s are" : " is"} not reporting (
      {summary.staleCameras.map((c, i) => (
        <span key={c} className="whitespace-nowrap">
          {i > 0 && ", "}
          {c}
        </span>
      ))}
      ),
      so {summary.unknown} slot{summary.unknown > 1 ? "s are" : " is"} shown as grey.
    </Notice>
  );
}
