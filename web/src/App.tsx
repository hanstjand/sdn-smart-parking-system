import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { BottomNav } from "./components/BottomNav.tsx";
import { ParkingProvider } from "./features/parking/useParking.tsx";
import { HomePage } from "./pages/HomePage.tsx";
import { MapPage } from "./pages/MapPage.tsx";

export function App() {
  return (
    <ParkingProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <BottomNav />
      </BrowserRouter>
    </ParkingProvider>
  );
}
