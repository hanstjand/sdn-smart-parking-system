import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router";
import { LotsProvider } from "./features/parking/useLots.tsx";
import { LotsPage } from "./pages/LotsPage.tsx";
import { MapPage } from "./pages/MapPage.tsx";

// URLs: "/" (choose a lot) and /{lotId} (its map).
export function App() {
  return (
    <LotsProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LotsPage />} />
          <Route path="/:lotId" element={<MapPage />} />
          <Route path="/:lotId/map" element={<OldMapUrl />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </LotsProvider>
  );
}

/** Links shared before the map moved to /{lotId}. */
function OldMapUrl() {
  return <Navigate to={`/${useParams().lotId}`} replace />;
}
