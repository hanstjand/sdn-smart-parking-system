# Firestore data contract

This is the only interface between the **inference servers** (writers) and the **web app** (reader).
If you write exactly this, the app works, whatever the number or size of the lots.

Every parking lot is self-contained under `lots/{lotId}`:

```
lots/{lotId}                         ← written once by `npm run seed` (name, map geometry, slot → camera mapping)
lots/{lotId}/slots/{slotId}          ← written by inference servers when a slot changes
lots/{lotId}/heartbeats/{serverId}   ← written by inference servers every cycle (which cameras are alive)
```

Lot ids come from `web/scripts/layout-config.ts` (`ntust-main` is the Unity lot; `ntust-lot-2` and `ntust-lot-3` are the other two). Slot ids
(`A01`) and camera ids (`cam-01`) only need to be unique **within** a lot, so every lot can number
its cameras from `cam-01`. In the app, each lot's map has its own URL: `/{lotId}`.

The web app is read-only (`firestore.rules`). Writers use the Firebase **Admin SDK** with a
service account key, which bypasses the rules.

## 1. `lots/{lotId}`: the lot (read it, don't write it)

Created by `web/scripts/seed-layout.ts` from `web/scripts/layout-config.ts`. The web app uses it to
draw the map (`x`, `y`, `w`, `h`, buildings, lanes, entrances). Inference servers can read it at startup to
learn which slots each camera covers:

```jsonc
// lots/ntust-main
{
  "name": "Lot 1", "building": "Building 1", "shape": "3 rows", "location": "Building 1",
  "slots": [
    { "id": "A01", "zoneId": "A", "cameraId": "cam-01", "x": 16.5, "y": 104.5, "w": 32.5, "h": 62 },
    // ... 30 slots (A01–C10), 5 per camera, cameras cam-01 … cam-06
  ],
  "zones": [...], "buildings": [...], "lanes": [...], "entrances": [...], "width": 358, "height": 485
}
```

In `ntust-main`, slots of one camera are numbered left to right: `cam-01` → `A01`–`A05`, `cam-02` → `A06`–`A10`, …

## 2. `lots/{lotId}/slots/{slotId}`: slot status

Document id = slot id (`A01`). Write it **when the detected status changes**. Rewriting
unchanged slots every frame only burns Firestore write quota.

| field        | type                       | meaning                                 |
|--------------|----------------------------|-----------------------------------------|
| `status`     | `"empty"` \| `"occupied"`  | YOLO result for this slot               |
| `confidence` | number 0–1                 | detection confidence for this decision  |
| `updatedAt`  | server timestamp           | when the status last changed            |

## 3. `lots/{lotId}/heartbeats/{serverId}`: liveness

One document per inference server (`inference-1`, `inference-2`) in each lot it serves. Every cycle (recommended every
**5–10 s**), merge-write the timestamp of each camera whose frames the server received:

```jsonc
{ "cameras": { "cam-01": <serverTimestamp>, "cam-02": <serverTimestamp>, ... }, "updatedAt": <serverTimestamp> }
```

The app takes the newest timestamp per camera across all servers of that lot. A camera whose newest heartbeat is
older than **30 s** is treated as offline, and its slots are shown grey ("no data"). This is what
makes SDN link failures visible in the app: when a path breaks, frames stop arriving, slots go grey;
after ONOS reroutes, heartbeats resume and the slots return to green or red. It does not matter
which server a camera's traffic is rerouted to.

## Python example (inference server)

```python
import firebase_admin
from firebase_admin import credentials, firestore

firebase_admin.initialize_app(credentials.Certificate("serviceAccount.json"))
db = firestore.client()
SERVER_ID = "inference-1"
LOT_ID = "ntust-main"
lot = db.collection("lots").document(LOT_ID)

layout = lot.get().to_dict()
slots_by_camera = {}
for s in layout["slots"]:
    slots_by_camera.setdefault(s["cameraId"], []).append(s["id"])

last_status = {}  # slot_id -> "empty" | "occupied"

def report(camera_id: str, results: dict[str, tuple[str, float]]):
    """results: slot_id -> (status, confidence) for one processed frame of camera_id."""
    batch = db.batch()
    for slot_id, (status, conf) in results.items():
        if last_status.get(slot_id) != status:
            last_status[slot_id] = status
            batch.set(lot.collection("slots").document(slot_id),
                      {"status": status, "confidence": conf, "updatedAt": firestore.SERVER_TIMESTAMP})
    batch.commit()

def heartbeat(alive_cameras: list[str]):
    """Call every 5-10 s with the cameras whose frames arrived since the last call."""
    lot.collection("heartbeats").document(SERVER_ID).set(
        {"cameras": {c: firestore.SERVER_TIMESTAMP for c in alive_cameras},
         "updatedAt": firestore.SERVER_TIMESTAMP},
        merge=True)
```

## Quota note

The free Spark plan allows 20,000 writes/day. Rough budget per hour of running:

| writer                                   | writes/hour |
|------------------------------------------|-------------|
| 2 servers, heartbeat every 10 s          | 720         |
| 2 servers, heartbeat every 5 s           | 1,440       |
| status changes (busy lot)                | a few hundred |
| `npm run simulate` (defaults)            | ~4,000      |
| `npm run simulate:cloud` (24/7 preset)   | ≤ 580 (≤ ~14,000/day) |
| every slot on every frame (30 × 1 fps)   | 108,000 ✗   |

So a few hours of demo per day is fine. For long development sessions, use the local emulator
(`npm run emulator`), which has no quota.

## Clock note

"Offline" compares server timestamps with the viewer's device clock, so the viewing device's clock
must be roughly correct (automatic time is fine).
