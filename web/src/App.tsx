import { useEffect, type ReactNode } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useParams } from "react-router";
import { BottomNav } from "./components/BottomNav.tsx";
import { Notice } from "./components/Notice.tsx";
import { rememberLot, recallLot } from "./features/parking/lastLot.ts";
import { LotsProvider, ParkingProvider, useLots } from "./features/parking/useParking.tsx";
import { HomePage } from "./pages/HomePage.tsx";
import { MapPage } from "./pages/MapPage.tsx";

// URLs: /{lotId} (overview) and /{lotId}/map. "/" opens the last lot used, or the first one.
export function App() {
  return (
    <LotsProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LotIndex />} />
          <Route path="/:lotId" element={<LotShell />}>
            <Route index element={<HomePage />} />
            <Route path="map" element={<MapPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </LotsProvider>
  );
}

function LotIndex() {
  const { lots, error } = useLots();
  if (error) return <Page><Notice tone="error">Can't load parking data: {error}</Notice></Page>;
  if (lots === undefined) return <Page><div className="h-52 animate-pulse rounded-3xl bg-zinc-200" aria-busy="true" /></Page>;
  if (lots.length === 0) {
    return (
      <Page>
        <Notice>
          No parking lots found. Run <code className="font-mono">npm run seed</code> in <code className="font-mono">web/</code>.
        </Notice>
      </Page>
    );
  }
  const last = recallLot();
  const target = lots.find((l) => l.id === last) ?? lots[0];
  return <Navigate to={`/${target.id}`} replace />;
}

function LotShell() {
  const { lotId = "" } = useParams();
  useEffect(() => rememberLot(lotId), [lotId]);
  return (
    <ParkingProvider key={lotId} lotId={lotId}>
      <Outlet />
      <BottomNav />
    </ParkingProvider>
  );
}

function Page({ children }: { children: ReactNode }) {
  return <main className="mx-auto max-w-3xl px-4 pt-6 pb-24">{children}</main>;
}
