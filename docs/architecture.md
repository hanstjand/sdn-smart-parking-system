# Architecture

```
Unity parking lots (3 lots, 16 virtual cameras)
        │ camera frames
        ▼
Mininet hosts ── OpenFlow switches (s1–s7) ── ONOS controller + routing app
        │            congestion-aware routing, link failover
        ▼
Inference servers 1–4 (Python + YOLO11n, Kaggle)  ← the backend
        │ slot status + camera heartbeats (Admin SDK)
        ▼
Firebase Firestore                                   ← database (BaaS)
        │ realtime listeners (onSnapshot)
        ▼
ParkSmart web app (Vite + React PWA)                 ← frontend only, read-only
```

| Part              | Folder              | Owner     | Notes |
|-------------------|---------------------|-----------|-------|
| Parking simulation| `unity/` (not in git) | team    | Unity project kept outside git; share separately |
| SDN               | `sdn/`              | team      | Mininet topology, ONOS routing/failover app |
| Inference         | `inference-server/` | team      | Must follow [INTEGRATION.md](INTEGRATION.md) |
| Database rules    | `firestore.rules`   | web       | Clients read-only |
| Web app           | `web/`              | web       | See root README |

## Web app design decisions

- **No hard-coded lots.** Each lot lives under `lots/{lotId}` (layout, slots, heartbeats); the map is
  drawn from the lot document. Adding or resizing a lot means editing
  `web/scripts/layout-config.ts` and re-running `npm run seed`.
- **Geometry and status are separate.** Inference servers only write small status documents;
  geometry is written once.
- **Camera liveness drives "no data".** Slots whose camera has been silent > 30 s turn grey, so
  network faults from the SDN experiments are visible to end users instead of showing stale colours.
- **One set of Firestore subscriptions for the whole app** (`LotsProvider`). The lot list compares all
  lots, so every lot stays subscribed and opening a map does not re-read anything. Each open client
  therefore reads every lot's heartbeats; with many lots, move to a per-lot summary document.
- **"Recommended"** is the lot with the most free slots among lots with complete data and more than
  20% free. At 20% or less a lot is "Almost full"; with any camera offline it is "Partial data".
- **"Rerouting"** is shown for a camera that went quiet less than 2 minutes ago. The app does not talk
  to ONOS; it only sees the missing heartbeats.

## Lot `ntust-main` (the Unity lot)

Matches the Unity scene: zones A, B, C × 10 slots = **30 slots**, 5 slots per camera = **6 cameras**
(`cam-01` … `cam-06` = CAM-A1, CAM-A2, CAM-B1, CAM-B2, CAM-C1, CAM-C2). As in Unity, each zone is a
single row with a lane below it.

The other lots are `ntust-lot-2` (L-shape, zones A–B, 20 slots, 4 cameras) and `ntust-lot-3` (U-shape,
zones A–C, 30 slots, 6 cameras). Nothing writes to them yet except `npm run simulate -- --lot <id>`.
