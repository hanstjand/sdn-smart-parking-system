import { collection, doc, onSnapshot, Timestamp, type FirestoreError } from "firebase/firestore";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { db, firebaseConfigured } from "../../lib/firebase.ts";
import { resolveStatus, summarize, type LotSummary } from "./summary.ts";
import { COLLECTIONS, LAYOUT_DOC_ID, type DisplayStatus, type Layout, type SlotState } from "./types.ts";

interface ParkingData {
  /** undefined while loading, null if the layout has not been seeded. */
  layout: Layout | null | undefined;
  states: ReadonlyMap<string, SlotState>;
  statuses: ReadonlyMap<string, DisplayStatus>;
  summary: LotSummary | null;
  error: string | null;
  /** Clock that ticks every few seconds, for "updated 5s ago" labels. */
  now: number;
}

const ParkingContext = createContext<ParkingData | null>(null);

const toMillis = (value: unknown) => (value instanceof Timestamp ? value.toMillis() : 0);

/** Re-renders every `intervalMs` so slots turn grey once their camera goes quiet. */
function useNow(intervalMs: number) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

/** Holds one set of Firestore listeners for the whole app, so switching pages doesn't resubscribe. */
export function ParkingProvider({ children }: { children: ReactNode }) {
  const [layout, setLayout] = useState<Layout | null | undefined>(undefined);
  const [states, setStates] = useState<ReadonlyMap<string, SlotState>>(new Map());
  const [cameraLastSeen, setCameraLastSeen] = useState<ReadonlyMap<string, number>>(new Map());
  const [error, setError] = useState<string | null>(
    firebaseConfigured ? null : "Firebase is not configured. Copy web/.env.example to web/.env and fill it in.",
  );
  const now = useNow(5_000);

  useEffect(() => {
    if (!firebaseConfigured) return;
    const onError = (e: FirestoreError) => setError(e.message);

    const unsubscribers = [
      onSnapshot(
        doc(db, COLLECTIONS.layout, LAYOUT_DOC_ID),
        (snap) => setLayout(snap.exists() ? (snap.data() as Layout) : null),
        onError,
      ),
      onSnapshot(
        collection(db, COLLECTIONS.slots),
        (snap) => {
          const next = new Map<string, SlotState>();
          snap.forEach((d) => {
            const v = d.data();
            if (v.status !== "empty" && v.status !== "occupied") return;
            next.set(d.id, { status: v.status, confidence: Number(v.confidence) || 0, updatedAt: toMillis(v.updatedAt) });
          });
          setStates(next);
        },
        onError,
      ),
      // Several inference servers may report the same camera (e.g. after SDN failover); keep the latest.
      onSnapshot(
        collection(db, COLLECTIONS.heartbeats),
        (snap) => {
          const next = new Map<string, number>();
          snap.forEach((d) => {
            for (const [camera, ts] of Object.entries(d.data().cameras ?? {})) {
              next.set(camera, Math.max(next.get(camera) ?? 0, toMillis(ts)));
            }
          });
          setCameraLastSeen(next);
        },
        onError,
      ),
    ];
    return () => unsubscribers.forEach((unsubscribe) => unsubscribe());
  }, []);

  const value = useMemo<ParkingData>(() => {
    if (!layout) return { layout, states, statuses: new Map(), summary: null, error, now };
    const statuses = new Map(layout.slots.map((s) => [s.id, resolveStatus(s, states.get(s.id), cameraLastSeen, now)]));
    return { layout, states, statuses, summary: summarize(layout, statuses, cameraLastSeen, now), error, now };
  }, [layout, states, cameraLastSeen, now, error]);

  return <ParkingContext value={value}>{children}</ParkingContext>;
}

export function useParking(): ParkingData {
  const ctx = useContext(ParkingContext);
  if (!ctx) throw new Error("useParking must be used inside <ParkingProvider>");
  return ctx;
}
