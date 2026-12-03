# Deployment guide

How to put ParkSmart online for **$0**: the web app on Firebase Hosting, data in Firestore, and the
24/7 simulator on our own Linux server. Follow the steps in order the first time. Section 6 covers
day-to-day operations.

| Part | Runs on | Cost |
|---|---|---|
| Web app (`web/dist`, static PWA) | Firebase Hosting → `https://<project-id>.web.app` | Free (Spark plan) |
| Database | Cloud Firestore, region `asia-east1` (Taiwan) | Free (Spark: 50k reads, 20k writes/day) |
| Simulator (until the inference servers exist) | Our Linux server, Docker | Free |
| Inference servers + SDN | Our Linux server / lab machines | Free |

The Firebase project stays on the **Spark plan with no billing account**. If a quota runs out,
Firestore stops accepting writes until the daily reset (midnight US Pacific time, 3 pm/4 pm Taiwan).
It never sends a bill.

---

## 1. Prerequisites

On your laptop:
- Node **24** (`nvm install 24 && nvm use 24`, or just `nvm use` inside the repo)
- `cd web && npm install`
- A Google account

On the Linux server (for section 5):
- Docker with the compose plugin: `docker compose version`
- Outbound HTTPS: `curl -I https://firestore.googleapis.com` should print an HTTP status line
- SSH access from your laptop

---

## 2. Create the Firebase project (once)

In the [Firebase console](https://console.firebase.google.com):

1. **Add project.** Pick a name, e.g. `parksmart-ntust`. Google Analytics is not needed.
   Note the **project ID** (e.g. `parksmart-ntust`). The app URL will be `https://<project-id>.web.app`.
2. **Build → Firestore Database → Create database**
   - Edition: **Standard** (if asked)
   - Location: **`asia-east1` (Taiwan)**. This cannot be changed later.
   - Rules: **production mode** (our `firestore.rules` replaces them in step 4)
3. **Project settings (gear) → General → Your apps → Add app → Web (`</>`)**
   - Nickname `parksmart-web`. Don't tick "Firebase Hosting" here (we configure it ourselves).
   - Copy the config values into `web/.env` (create it from `web/.env.example`):
     ```dotenv
     VITE_FIREBASE_API_KEY=AIza...
     VITE_FIREBASE_AUTH_DOMAIN=parksmart-ntust.firebaseapp.com
     VITE_FIREBASE_PROJECT_ID=parksmart-ntust
     VITE_FIREBASE_APP_ID=1:1234567890:web:abc123
     VITE_USE_EMULATOR=false
     FIREBASE_SERVICE_ACCOUNT=./serviceAccount.json
     ```
4. **Project settings → Service accounts → Generate new private key.** Save the file as
   `web/serviceAccount.json`.

> **Secrets:** `serviceAccount.json` gives full write access to the database. It is in `.gitignore`.
> Never commit it, paste it in chat, or put it in the web app. The `VITE_FIREBASE_*` values are *not*
> secret: they ship inside every Firebase web app, and access is controlled by `firestore.rules`.

---

## 3. Connect the Firebase CLI (once)

From the **repo root**:

```bash
npx firebase-tools@13 login                 # opens a browser
npx firebase-tools@13 use --add             # pick your project, alias: default
```

This writes your project ID into `.firebaserc`. The local emulator (`npm run emulator`) keeps using
the offline `demo-parksmart` project, so local development is unaffected.

---

## 4. Seed the layout and deploy the web app

From `web/`:

```bash
npm run seed       # → Seeded ntust-main "Lot 1": 3 zones, 30 slots, 6 cameras (…), then Lot 2 and Lot 3
npm run deploy     # checks .env → builds → deploys Hosting + Firestore rules
```

`npm run deploy` refuses to run if `web/.env` still points to the emulator or is missing config, because
these values are baked into the bundle at build time. On success it prints the **Hosting URL**.

Open it. You should see the list of lots, each marked **"No data"**. That is correct: the
layouts exist, but nothing is reporting slot statuses yet. Section 5 fixes that for Lot 1.

Updating a site from before the lot list existed? Run `npm run deploy` first and `npm run seed` second:
the old app can't draw the new layouts, but the new app can draw the old one.

On a phone, open the URL and choose **Add to Home Screen** to install it as an app.

---

## 5. Run the simulator 24/7 on the Linux server

The simulator writes the same data the inference servers will write later (see
[INTEGRATION.md](INTEGRATION.md)). The `simulate:cloud` preset follows a weekday curve in Taiwan time
(near empty at night, nearly full around noon), ticks every 10 s, and uses at most ~14,000
writes/day.

### 5.1 Copy the files

From the **repo root** on your laptop (`web/serviceAccount.json` must exist, it is copied along):

```bash
rsync -av --exclude node_modules --exclude dist web/ <user>@<server>:parksmart-web/
```

If you have an entry for the server in `~/.ssh/config`, use its alias instead of `<user>@<server>`.

### 5.2 Start it

On the server:

```bash
cd ~/parksmart-web
docker compose up -d --build
docker compose logs -f
```

Expected output (Ctrl-C only stops following the logs):

```
Firestore project parksmart-ntust
Simulating 30 slots on 6 cameras every 10s (profile daily, 30 slots initialised). …
22:41:10  1 changed | free 25/30 | target 18%
```

Within ~10 s the web app turns green and red. `restart: unless-stopped` brings the simulator back
after crashes and server reboots. On restart it continues from the statuses already in Firestore.

If the server needs a proxy for internet access, uncomment the `https_proxy` lines in
`compose.yaml` before `docker compose up`.

---

## 6. Operations

| Task | Command |
|---|---|
| Redeploy the web app after code changes | `cd web && npm run deploy` |
| Update the simulator after code changes | `rsync` again (5.1), then on the server `docker compose up -d --build` |
| See what the simulator is doing | `docker compose logs -f` (on the server, in `~/parksmart-web`) |
| Stop / start the simulator | `docker compose down` / `docker compose up -d` |
| Check quota usage | Firebase console → Firestore → **Usage** tab |

### Demo: SDN link failure

```bash
docker attach parksmart-simulator     # on the server
down cam-03                           # B01–B05 turn grey in the app within 30 s, the lot shows "1 camera offline"
up all                                # back to normal within ~10 s
fill A / free A                       # force a zone full / empty (drifts back over time)
```

Detach with **Ctrl-P, Ctrl-Q**. Ctrl-C stops the simulator (Docker restarts it).
Don't run `npm run simulate` from a laptop against the same project at the same time. Both would
write the same slots.

### Add or resize a parking lot

1. Edit `web/scripts/layout-config.ts` (one entry per lot) and run `npm run seed` (from `web/`, against the cloud project).
2. Restart the simulator so it loads the new layout: `docker compose restart` on the server. It simulates
   the first lot in the config; add `--lot <id>` to the `simulate:cloud` script for another one. Each simulated lot uses up to ~14,000
   of the 20,000 free writes/day, so don't run several around the clock.
3. No redeploy of the web app is needed. It draws whatever layout is in Firestore.

### Hand over to the real inference servers

When the inference servers write to Firestore following [INTEGRATION.md](INTEGRATION.md), stop the
simulator with `docker compose down`. The web app needs no change.

---

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `npm run deploy` says "Not deploying" | Fix the listed `web/.env` values (section 2.3). |
| App says "Firebase is not configured" | The site was built without `web/.env`. Fill it and `npm run deploy` again. |
| App says "No parking lots found" or "No parking lot …" | Run `npm run seed` against the cloud project (`VITE_USE_EMULATOR=false`). |
| App shows "Missing or insufficient permissions" and the old Home / Map bar | The browser still runs a cached version from before 2026-12-03. Reload the page twice. Later versions update themselves. |
| App shows "Missing or insufficient permissions" | Rules not deployed: `npm run deploy` (deploys `firestore:rules` too). |
| Every slot grey on the live site | Simulator/inference not running or not reaching Firestore: check `docker compose logs`. Also check the viewing device's clock is set automatically. |
| Some slots grey + "Partial data" | Those cameras stopped reporting (expected after `down cam-…`, or a real link failure). |
| Container keeps restarting, log says "Service account key not found" | `serviceAccount.json` wasn't copied to `~/parksmart-web/`. If Docker created a *folder* with that name, delete it, copy the file, `docker compose up -d`. |
| Logs show `RESOURCE_EXHAUSTED` / quota exceeded | Daily free quota used up (often from running `npm run simulate` at full speed against the cloud). It resets at midnight US Pacific time. Use the emulator for development. |
| Simulator can't connect (timeouts) from the server | No outbound HTTPS. Check `curl -I https://firestore.googleapis.com` and set the proxy in `compose.yaml`. |
| `firebase-tools` warns about the `superstatic` Node engine | Harmless (only used by the Hosting emulator). |

If the service account key ever leaks: Google Cloud console → IAM → Service accounts → the
`firebase-adminsdk` account → Keys → delete it, generate a new one, and copy it to the server again.
