import { existsSync, readFileSync, statSync } from "node:fs";
import { cert, initializeApp } from "firebase-admin/app";
import { getFirestore } from "firebase-admin/firestore";

/** Must match the emulator project in package.json and src/lib/firebase.ts. */
const EMULATOR_PROJECT_ID = "demo-parksmart";

try {
  process.loadEnvFile(".env");
} catch {
  // .env is optional when FIRESTORE_EMULATOR_HOST or FIREBASE_SERVICE_ACCOUNT is set in the shell
}

export function initDb() {
  if (process.env.VITE_USE_EMULATOR === "true") {
    process.env.FIRESTORE_EMULATOR_HOST ??= "127.0.0.1:8080";
  }

  if (process.env.FIRESTORE_EMULATOR_HOST) {
    // Stop the SDK probing for a GCP metadata server, which only produces a warning locally.
    process.env.METADATA_SERVER_DETECTION ??= "none";
    initializeApp({ projectId: EMULATOR_PROJECT_ID });
    console.log(`Firestore emulator at ${process.env.FIRESTORE_EMULATOR_HOST} (project ${EMULATOR_PROJECT_ID})`);
  } else {
    const keyPath = process.env.FIREBASE_SERVICE_ACCOUNT ?? "./serviceAccount.json";
    // A missing bind-mounted file shows up as an empty directory inside Docker
    if (!existsSync(keyPath) || !statSync(keyPath).isFile()) {
      console.error(
        `Service account key not found at ${keyPath}.\n` +
          "Download it from Firebase console → Project settings → Service accounts, " +
          "or set VITE_USE_EMULATOR=true to use the local emulator.",
      );
      process.exit(1);
    }
    const key = JSON.parse(readFileSync(keyPath, "utf8"));
    initializeApp({ credential: cert(key) });
    console.log(`Firestore project ${key.project_id}`);
  }

  return getFirestore();
}
