import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { registerSW } from "virtual:pwa-register";
import { App } from "./App.tsx";
import "./index.css";

// The service worker opens the cached app first. As soon as it has downloaded a new deploy this
// reloads the page, so nobody stays on an old version that no longer matches the Firestore data.
registerSW({
  immediate: true,
  onRegisteredSW(_url, registration) {
    // An installed app can stay open for days without a page load; check when it comes back into view.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") registration?.update().catch(() => {}); // offline: try again next time
    });
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
