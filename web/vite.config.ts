/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["icon.svg"],
      manifest: {
        name: "ParkSmart",
        short_name: "ParkSmart",
        description: "Real-time parking availability from the SDN smart parking system",
        theme_color: "#15803d",
        background_color: "#f6f7f5",
        display: "standalone",
        start_url: "/",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
        ],
      },
    }),
  ],
  // The Firestore SDK alone is ~500 kB minified; that is expected for a realtime Firestore app.
  build: { chunkSizeWarningLimit: 900 },
  test: {
    environment: "node",
  },
});
