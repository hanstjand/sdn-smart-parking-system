// Runs before `npm run deploy`. VITE_* values are baked into the bundle at build
// time, so a wrong .env would ship an app that talks to localhost or to nothing.
try {
  process.loadEnvFile(".env");
} catch {
  // fall through to the checks below
}

const problems: string[] = [];
if (process.env.VITE_USE_EMULATOR === "true") problems.push("VITE_USE_EMULATOR must be false (or removed) in web/.env");
for (const key of ["VITE_FIREBASE_API_KEY", "VITE_FIREBASE_PROJECT_ID", "VITE_FIREBASE_APP_ID"]) {
  if (!process.env[key]) problems.push(`${key} is empty in web/.env`);
}

if (problems.length) {
  console.error(`Not deploying:\n  - ${problems.join("\n  - ")}`);
  process.exit(1);
}
console.log(`Deploy config OK (project ${process.env.VITE_FIREBASE_PROJECT_ID})`);
