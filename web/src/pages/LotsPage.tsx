import { Notice } from "../components/Notice.tsx";
import { LotCard } from "../features/parking/LotCard.tsx";
import { recommendedLot } from "../features/parking/summary.ts";
import { useLots } from "../features/parking/useLots.tsx";

export function LotsPage() {
  const { lots, error, now } = useLots();
  const recommended = lots && recommendedLot(lots);

  return (
    <main className="mx-auto max-w-md px-5 pt-6 pb-10 lg:max-w-5xl">
      <header className="flex items-center gap-3">
        <span className="flex size-10 items-center justify-center rounded-xl bg-brand text-xl font-bold text-white" aria-hidden>
          P
        </span>
        <div>
          <h1 className="text-xl leading-6 font-bold">ParkSmart</h1>
          <p className="text-[13px] leading-4 text-zinc-600">Where do you want to park?</p>
        </div>
      </header>

      <h2 className="mt-5 mb-2.5 text-sm leading-5 font-semibold text-zinc-700">Parking lots</h2>
      {error ? (
        <Notice tone="error">Can't load parking data: {error}</Notice>
      ) : lots === undefined ? (
        <div className="grid gap-3 lg:grid-cols-3" aria-busy="true" aria-label="Loading">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-32 animate-pulse rounded-[20px] bg-zinc-200" />
          ))}
        </div>
      ) : lots.length === 0 ? (
        <Notice>
          No parking lots found. Run <code className="font-mono">npm run seed</code> in <code className="font-mono">web/</code>.
        </Notice>
      ) : (
        <ul className="grid gap-3 lg:grid-cols-3">
          {lots.map((lot) => (
            <li key={lot.id}>
              <LotCard lot={lot} recommended={lot.id === recommended} now={now} />
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
