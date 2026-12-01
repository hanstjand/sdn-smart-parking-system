import { initializeApp } from "firebase/app";
import { connectFirestoreEmulator, getFirestore } from "firebase/firestore";

const env = import.meta.env;
const useEmulator = env.VITE_USE_EMULATOR === "true";

export const firebaseConfigured = useEmulator || Boolean(env.VITE_FIREBASE_PROJECT_ID);

const app = initializeApp(
  useEmulator
    ? // Must match the emulator project in package.json and scripts/lib/admin.ts
      { projectId: "demo-parksmart", apiKey: "demo" }
    : {
        apiKey: env.VITE_FIREBASE_API_KEY,
        authDomain: env.VITE_FIREBASE_AUTH_DOMAIN,
        projectId: env.VITE_FIREBASE_PROJECT_ID,
        appId: env.VITE_FIREBASE_APP_ID,
      },
);

export const db = getFirestore(app);

if (useEmulator) {
  // location.hostname so a phone on the same Wi-Fi can reach the emulator too
  connectFirestoreEmulator(db, location.hostname, 8080);
}
