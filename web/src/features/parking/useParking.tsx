import { collection, onSnapshot, Timestamp, type FirestoreError } from "firebase/firestore";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { db, firebaseConfigured } from "../../lib/firebase.ts";
import { resolveStatus, summarize, type LotSummary } from "./summary.ts";
import { LOTS_COLLECTION, paths, type DisplayStatus, type Layout, type SlotState } from "./types.ts";

const NOT_CONFIGURED = "Firebase is not configured. Copy web/.env.example to web/.env and fill it in.";

export interface LotInfo {
  id: string;
  layout: Layout;
}

interface LotsData {
  /** undefined while loading. Sorted by name. */
  lots: LotInfo[] | undefined;
  error: string | null;
}

interface ParkingData {
  lotId: string;
  lots: LotInfo[];
  /** undefined while loading, null if this lot does not exist. */
  layout: Layout | null | undefined;
  states: ReadonlyMap<string, SlotState>;
  statuses: ReadonlyMap<string, DisplayStatus>;
  summary: LotSummary | null;
  error: string | null;
  /** Clock that ticks every few seconds, for "updated 5s ago" labels. */
  now: number;
}

const LotsContext = createContext<LotsData | null>(null);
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

/** Lists every lot with its layout. One listener for the whole app. */
export function LotsProvider({ children }: { children: ReactNode }) {
  const [lots, setLots] = useState<LotInfo[] | undefined>(undefined);
  const [error, setError] = useState<string | null>(firebaseConfigured ? null : NOT_CONFIGURED);

  useEffect(() => {
    if (!firebaseConfigured) return;
    return onSnapshot(
      collection(db, LOTS_COLLECTION),
      (snap) => {
        const next = snap.docs.map((d) => ({ id: d.id, layout: d.data() as Layout }));
        next.sort((a, b) => a.layout.name.localeCompare(b.layout.name) || a.id.localeCompare(b.id));
        setLots(next);
      },
      (e: FirestoreError) => setError(e.message),
    );
  }, []);

  const value = useMemo(() => ({ lots, error }), [lots, error]);
  return <LotsContext value={value}>{children}</LotsContext>;
}

export function useLots(): LotsData {
  const ctx = useContext(LotsContext);
  if (!ctx) throw new Error("useLots must be used inside <LotsProvider>");
  return ctx;
}

/**
 * Live slot statuses and camera heartbeats for one lot. Mount it with `key={lotId}` so
 * switching lots starts from empty state instead of briefly showing the previous lot.
 */
export function ParkingProvider({ lotId, children }: { lotId: string; children: ReactNode }) {
  const { lots, error: lotsError } = useLots();
  const [states, setStates] = useState<ReadonlyMap<string, SlotState>>(new Map());
  const [cameraLastSeen, setCameraLastSeen] = useState<ReadonlyMap<string, number>>(new Map());
  const [error, setError] = useState<string | null>(null);
  const now = useNow(5_000);

  const layout = lots === undefined ? undefined : (lots.find((l) => l.id === lotId)?.layout ?? null);

  useEffect(() => {
    if (!firebaseConfigured) return;
    const onError = (e: FirestoreError) => setError(e.message);

    const unsubscribers = [
      onSnapshot(
        collection(db, paths.slots(lotId)),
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
        collection(db, paths.heartbeats(lotId)),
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
  }, [lotId]);

  const value = useMemo<ParkingData>(() => {
    const base = { lotId, lots: lots ?? [], layout, states, error: lotsError ?? error, now };
    if (!layout) return { ...base, statuses: new Map(), summary: null };
    const statuses = new Map(layout.slots.map((s) => [s.id, resolveStatus(s, states.get(s.id), cameraLastSeen, now)]));
    return { ...base, statuses, summary: summarize(layout, statuses, cameraLastSeen, now) };
  }, [lotId, lots, layout, states, cameraLastSeen, now, lotsError, error]);

  return <ParkingContext value={value}>{children}</ParkingContext>;
}

export function useParking(): ParkingData {
  const ctx = useContext(ParkingContext);
  if (!ctx) throw new Error("useParking must be used inside <ParkingProvider>");
  return ctx;
}
