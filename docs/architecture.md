# Architecture

```
Unity parking lot (24 virtual cameras)
        │ camera frames
        ▼
Mininet hosts ── OpenFlow switches (s1–s4) ── ONOS controller + routing app
        │            congestion-aware routing, link failover
        ▼
Inference server 1 / 2  (Python + YOLO11n)         ← the backend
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

- **No hard-coded lot.** The map is drawn from `layout/main`; resizing the lot means editing
  `web/scripts/layout-config.ts` and re-running `npm run seed`.
- **Geometry and status are separate.** Inference servers only write small status documents;
  geometry is written once.
- **Camera liveness drives "no data".** Slots whose camera has been silent > 30 s turn grey, so
  network faults from the SDN experiments are visible to end users instead of showing stale colours.
- **One Firestore subscription for the whole app** (`ParkingProvider`), so navigating between
  pages does not re-read the collection.

## Default lot

3 islands × 2 rows × 20 slots = **120 slots** in zones A–F, 5 slots per camera = **24 cameras**.
One-way loop: enter bottom-left, north on the left aisle, east along the cross aisles, south on the
right aisle, exit bottom-right.
