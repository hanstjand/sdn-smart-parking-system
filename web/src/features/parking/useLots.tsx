import { collection, onSnapshot, Timestamp, type FirestoreError, type QuerySnapshot } from "firebase/firestore";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { db, firebaseConfigured } from "../../lib/firebase.ts";
import { resolveStatus, summarize, type LotSummary } from "./summary.ts";
import { LOTS_COLLECTION, paths, type DisplayStatus, type Layout, type SlotState } from "./types.ts";

const NOT_CONFIGURED = "Firebase is not configured. Copy web/.env.example to web/.env and fill it in.";

export interface Lot {
  id: string;
  layout: Layout;
  states: ReadonlyMap<string, SlotState>;
  cameraLastSeen: ReadonlyMap<string, number>;
  statuses: ReadonlyMap<string, DisplayStatus>;
  /** null until the first slot and camera data has arrived. */
  summary: LotSummary | null;
}

interface LotsData {
  /** undefined while loading. Sorted by name. */
  lots: Lot[] | undefined;
  error: string | null;
  /** Clock that ticks every second, for "updated 5 s ago" labels. */
  now: number;
}

type LotInfo = Pick<Lot, "id" | "layout">;
type ByLot<T> = Readonly<Record<string, ReadonlyMap<string, T>>>;

const LotsContext = createContext<LotsData | null>(null);

const toMillis = (value: unknown) => (value instanceof Timestamp ? value.toMillis() : 0);

function readSlots(snap: QuerySnapshot) {
  const states = new Map<string, SlotState>();
  snap.forEach((d) => {
    const v = d.data();
    if (v.status !== "empty" && v.status !== "occupied") return;
    states.set(d.id, { status: v.status, confidence: Number(v.confidence) || 0, updatedAt: toMillis(v.updatedAt) });
  });
  return states;
}

/** Several inference servers may report the same camera (e.g. after SDN failover); keep the latest. */
function readHeartbeats(snap: QuerySnapshot) {
  const lastSeen = new Map<string, number>();
  snap.forEach((d) => {
    for (const [camera, ts] of Object.entries(d.data().cameras ?? {})) {
      lastSeen.set(camera, Math.max(lastSeen.get(camera) ?? 0, toMillis(ts)));
    }
  });
  return lastSeen;
}

/** Re-renders every `intervalMs` so slots turn grey once their camera goes quiet. */
function useNow(intervalMs: number) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

/**
 * Every lot with its live slot statuses. The lot list compares all lots, so all of them stay
 * subscribed for as long as the app is open; opening a lot's map then costs no extra reads.
 */
export function LotsProvider({ children }: { children: ReactNode }) {
  const [infos, setInfos] = useState<LotInfo[] | undefined>(undefined);
  const [states, setStates] = useState<ByLot<SlotState>>({});
  const [lastSeen, setLastSeen] = useState<ByLot<number>>({});
  const [error, setError] = useState<string | null>(firebaseConfigured ? null : NOT_CONFIGURED);
  const now = useNow(1_000);

  useEffect(() => {
    if (!firebaseConfigured) return;
    return onSnapshot(
      collection(db, LOTS_COLLECTION),
      (snap) => {
        const next = snap.docs.map((d) => ({ id: d.id, layout: d.data() as Layout }));
        next.sort(
          (a, b) => a.layout.name.localeCompare(b.layout.name, undefined, { numeric: true }) || a.id.localeCompare(b.id),
        );
        setInfos(next);
      },
      (e) => setError(e.message),
    );
  }, []);

  // A string, so that re-seeding a layout doesn't resubscribe every lot.
  const lotIds = infos?.map((l) => l.id).join("/");
  useEffect(() => {
    if (!lotIds) return;
    const onError = (e: FirestoreError) => setError(e.message);
    const unsubscribers = lotIds.split("/").flatMap((id) => [
      onSnapshot(collection(db, paths.slots(id)), (snap) => setStates((all) => ({ ...all, [id]: readSlots(snap) })), onError),
      onSnapshot(collection(db, paths.heartbeats(id)), (snap) => setLastSeen((all) => ({ ...all, [id]: readHeartbeats(snap) })), onError),
    ]);
    return () => unsubscribers.forEach((unsubscribe) => unsubscribe());
  }, [lotIds]);

  const value = useMemo<LotsData>(() => {
    const lots = infos?.map(({ id, layout }): Lot => {
      const slotStates = states[id] ?? new Map<string, SlotState>();
      const cameraLastSeen = lastSeen[id] ?? new Map<string, number>();
      const statuses = new Map(layout.slots.map((s) => [s.id, resolveStatus(s, slotStates.get(s.id), cameraLastSeen, now)]));
      const loaded = id in states && id in lastSeen;
      return {
        id,
        layout,
        states: slotStates,
        cameraLastSeen,
        statuses,
        summary: loaded ? summarize(layout, statuses, cameraLastSeen, now) : null,
      };
    });
    return { lots, error, now };
  }, [infos, states, lastSeen, error, now]);

  return <LotsContext value={value}>{children}</LotsContext>;
}

export function useLots(): LotsData {
  const ctx = useContext(LotsContext);
  if (!ctx) throw new Error("useLots must be used inside <LotsProvider>");
  return ctx;
}
