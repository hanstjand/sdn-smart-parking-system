# SDN-Enabled Cloud-Based Smart Parking System

Real-time parking availability: Unity cameras → SDN (Mininet + ONOS) → YOLO11n inference servers →
Firebase Firestore → **ParkSmart** web app (installable PWA).

```
.
├── docs/                 DEPLOYMENT.md, architecture.md, INTEGRATION.md (Firestore data contract),
│                         network-rules.html (topology + routing rules, open in a browser), camera-samples/
├── web/                  ParkSmart web app (Vite + React + TypeScript + Tailwind)
├── inference-server/     YOLO11n inference on Kaggle (two notebooks, srv1–srv4) → Firestore
├── sdn/                  ONOS VM: Mininet topology v3, routing app, Unity → servers → cloud pipeline
├── firebase.json         Firebase CLI config (hosting → web/dist, Firestore rules)
└── firestore.rules       clients read-only; writers use the Admin SDK
```

Put the proposal PDF in `docs/` too. The Unity project stays out of git (see `.gitignore`).

## Web app

Features: a list of parking lots with live availability and a recommended lot, and a schematic map per
lot drawn from the layout data (building, zones, lanes, IN/OUT) with a suggested free spot and spot
details. Slots turn grey ("no data") and the lot shows which camera is offline when a camera stops
reporting (e.g. during an SDN link failure).

### Requirements

- Node **24 LTS** (≥ 24.12, required by the Firebase SDK). `nvm install` / `nvm use` read it from `.nvmrc`
- npm 11 may list blocked install scripts (esbuild, protobufjs, …). That's expected: the app,
  tests, build and scripts all work without them, so there's nothing to approve.
- Java 11+ only if you want the local Firestore emulator

### Run locally with the emulator (no Firebase project needed)

```bash
cd web
npm install
npm run emulator                              # terminal 1, keep running
VITE_USE_EMULATOR=true npm run seed           # terminal 2, writes the three lots
VITE_USE_EMULATOR=true npm run simulate       # terminal 2, fake camera data; type `help`
VITE_USE_EMULATOR=true npm run dev            # terminal 3 → http://localhost:5173
```

Or put `VITE_USE_EMULATOR=true` in `web/.env` once instead of prefixing each command.

In the simulator, `down cam-03` makes B01–B05 turn grey in the app after 30 s; `up all` brings
them back. `fill A` / `free all` force zones full or empty. One simulator drives one lot (Lot 1 by
default); run `npm run simulate -- --lot ntust-lot-2` and `--lot ntust-lot-3` in more terminals for the others.

### Run against real Firebase

1. Create a Firebase project, enable **Firestore**, and add a **Web app**.
2. `cp web/.env.example web/.env` and fill in the web app config. Set `VITE_USE_EMULATOR=false`.
3. Download a service account key (Project settings → Service accounts) to `web/serviceAccount.json`.
   Never commit it.
4. `npm run seed` once, then `npm run dev` (and `npm run simulate` if the inference servers are not running).
5. Deploy the rules: `npx firebase-tools deploy --only firestore:rules --project <your-project-id>`.

### Run the simulator 24/7 on a Linux server (Docker)

Keeps the online app changing all day until the real inference servers take over. The `simulate:cloud`
preset follows a weekday curve in Taiwan time (empty at night, nearly full around noon), ticks every
10 s and stays under ~14,000 Firestore writes/day, inside the free 20,000.

The server needs Docker with the compose plugin and outbound HTTPS. No public IP or open ports are needed.
Check with `curl -I https://firestore.googleapis.com`. Run `npm run seed` against the cloud project once
(from your laptop) before starting.

```bash
# from your laptop: copy web/ without node_modules, plus the service account key
rsync -av --exclude node_modules --exclude dist web/ user@server:parksmart-web/

# on the server
cd ~/parksmart-web
docker compose up -d --build      # starts now and after every reboot
docker compose logs -f            # one line per tick: changes, free slots, target occupancy
```

- **Demo commands:** `docker attach parksmart-simulator`, then type `down cam-03`, `up all`, `fill A`, …
  Detach with **Ctrl-P Ctrl-Q**. Ctrl-C stops the simulator, and Docker restarts it.
- **Don't** run `npm run simulate` against the same Firebase project at the same time. Both would
  write the same slots and the map would flicker.
- **Update after code changes:** copy the files again, then `docker compose up -d --build`. Stop with `docker compose down`.
- **Behind a proxy:** uncomment the `https_proxy` lines in `web/compose.yaml`.
- Restarts continue from the slot statuses already in Firestore; they don't reshuffle the lot.

### Add or resize a parking lot

Each lot is one entry in `web/scripts/layout-config.ts`: name, building, shape (`rows`, `l` or `u`), zones,
slots per zone and slots per camera. Add or edit an entry and run `npm run seed`. The app lists every lot
at `/`, and each lot's map has its own URL (`/ntust-main`). Simulate a specific lot with `npm run simulate -- --lot <id>`.
The app needs no changes.

### Scripts (in `web/`)

| command            | what it does |
|--------------------|--------------|
| `npm run dev`      | dev server |
| `npm test`         | unit tests (summary logic, layout generator) |
| `npm run build`    | type-check + production build to `web/dist` |
| `npm run seed`     | write every lot to `lots/{lotId}`, remove slots no longer in a lot (`-- --remove-legacy` also deletes the pre-multi-lot `layout/`, `slots/`, `heartbeats/`) |
| `npm run simulate` | stand-in for the inference servers (fast, for local demos) |
| `npm run simulate:cloud` | 24/7 preset: daily occupancy curve, quota-friendly (used by Docker) |
| `npm run emulator` | local Firestore emulator on port 8080 |

### Deploy

Step-by-step guide (Firebase project, Hosting, Firestore, 24/7 simulator, troubleshooting):
**[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**. Short version, once `web/.env` has the real project config:
`cd web && npm run seed && npm run deploy`.
