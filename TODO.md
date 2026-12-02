# TODO: match the app to the Unity parking lot (30 slots)

_Written 2026-12-02._

The app currently shows **120 slots** (6 zones A–F × 20 slots, 24 cameras). This comes from the
default `web/scripts/layout-config.ts`. The Unity simulation, which is what the real pipeline sees,
has **30 slots**: 3 zones (A, B, C) × 10 slots, with 6 cameras of 5 slots each.

The app should show the 30 Unity slots, so the demo shows real data coming through
Unity → SDN (Mininet/ONOS) → srv1/srv2 → cloud YOLO → Firestore → app.

## Target layout

| Zone | Slots   | Unity camera | App camera id | Mininet host → server |
|------|---------|--------------|---------------|-----------------------|
| A    | A01–A05 | CAM-A1       | `cam-01`      | h1 → srv1             |
| A    | A06–A10 | CAM-A2       | `cam-02`      | h2 → srv1             |
| B    | B01–B05 | CAM-B1       | `cam-03`      | h3 → srv1             |
| B    | B06–B10 | CAM-B2       | `cam-04`      | h4 → srv2             |
| C    | C01–C05 | CAM-C1       | `cam-05`      | h5 → srv2             |
| C    | C06–C10 | CAM-C2       | `cam-06`      | h6 → srv2             |

`buildLayout` already numbers cameras this way (left to right, row by row), so `cam-01`…`cam-06`
line up with the Unity camera order.

## 1. Web app (`web/`)

- [x] **`web/scripts/layout-config.ts`**: set `slotsPerRow: 10` (keep `slotsPerCamera: 5`) and use
      zones A, B, C.
- [x] **3 zones is an odd number of rows**, but `islands` is typed as pairs (`[string, string][]`).
      Choose one, ideally matching how the rows sit in the Unity scene:
  - (a) Allow a single-row island in `web/scripts/lib/build-layout.ts`, e.g.
        `islands: [["A", "B"], ["C"]]`. Change the `LotConfig.islands` type to
        `([string, string] | [string])[]`, skip `addRow` for the missing second row, and check the
        height and aisle maths.
  - (b) Keep pairs and add an empty fourth row. Not recommended: it shows 10 slots that have no camera.
- [x] **`web/scripts/lib/build-layout.test.ts`**: the test still expects 120 slots and 24 cameras.
      Change it to 30 slots and 6 cameras. Add a test for the single-row island if you choose (a).
- [x] **`README.md` / `docs/INTEGRATION.md`**: replace "120 slots / cam-01 … cam-24" with
      30 slots / cam-01 … cam-06.
- [x] Run `npm test`, then `npm run seed`. Seeding rewrites the lot layout and **deletes the old slot
      documents** (A11–A20, D–F) automatically.

## 2. Stop the simulator before the demo

The app currently says "Live · updated just now" with 29 occupied, so a simulator is writing data.
It isn't the Unity pipeline, which doesn't write `slots/` yet.

- [x] Stop `npm run simulate` (local) and the Docker `parksmart-simulator` (`docker compose down`),
      if either is running.
- [x] Delete the old single-lot data with `npm run seed -- --remove-legacy` (top-level `layout/`, `slots/`,
      `heartbeats/`, incl. `heartbeats/cloud-sim`), and `lots/ntust-main/heartbeats/simulator` if present. Otherwise the
      simulator's cameras look alive for up to 30 s after it stops. They're also not part of the
      real demo.

## 3. Inference side (Colab, `colab_inference_server.ipynb`)

The Colab server (YOLO11n `best.pt`) already receives the frames and detects cars. Today it writes
car **boxes and counts** per camera to a temporary `parking` collection, which the app does not read.
The app needs **per-slot status** plus a **heartbeat**. Full contract: `docs/INTEGRATION.md`.

### What to write after each inference

| When | Firestore path | Data |
|---|---|---|
| A slot's status **changes** (not every frame) | `lots/ntust-main/slots/{slotId}` (e.g. `A01`) | `{status: "empty" \| "occupied", confidence: 0–1, updatedAt: SERVER_TIMESTAMP}` |
| Every **5 s** per server | `lots/ntust-main/heartbeats/inference-1` (srv1) or `inference-2` (srv2) | `{cameras: {"cam-01": SERVER_TIMESTAMP, …}, updatedAt: SERVER_TIMESTAMP}`, merge-write, only cameras whose frames arrived |
| — | `parking/*` | Keep writing for now (useful for debugging the slot boxes); stop and delete it once the map works |

Without the heartbeat, the app treats every camera as offline and shows all slots grey, even if the
slots are written correctly. Heartbeats stopping is also what shows an SDN link failure in the app.

### Camera mapping

| Unity camera (`X-Camera`) | App camera id | Slots | Mininet host → server (`X-Server`) | Heartbeat doc |
|---|---|---|---|---|
| `CAM-A1_A01-A05` | `cam-01` | A01–A05 | h1 → srv1 | `inference-1` |
| `CAM-A2_A06-A10` | `cam-02` | A06–A10 | h2 → srv1 | `inference-1` |
| `CAM-B1_B01-B05` | `cam-03` | B01–B05 | h3 → srv1 | `inference-1` |
| `CAM-B2_B06-B10` | `cam-04` | B06–B10 | h4 → srv2 | `inference-2` |
| `CAM-C1_C01-C05` | `cam-05` | C01–C05 | h5 → srv2 | `inference-2` |
| `CAM-C2_C06-C10` | `cam-06` | C06–C10 | h6 → srv2 | `inference-2` |

The heartbeat doc follows `X-Server`, not the camera, so after ONOS reroutes a camera to the other
server the app keeps working.

### Status (2026-12-02): implemented, not yet run live

Code: `amn_project/unity_integration/colab_inference_server.ipynb`, **cell 4b** (also as
`parksmart_slots_cell.py`). It reads every new YOLO result in Colab and writes `lots/ntust-main/slots/*`
and `heartbeats/inference-1|2` exactly as above.

- [x] **Unity frame bug fixed** (`Assets/CameraStreamer.cs`). Each slot camera draws into half of a
      display (`camera.rect`), so the streamer only redrew half of its shared 640×480 frame. The other
      half still showed the previous camera, which explains the "two bands" and the identical boxes
      (CAM-A1/C2, A2/B1, B2/C1). Now every camera renders full-view into its own **960×270** frame
      (same 16:4.5 aspect as the YOLO training images 1280×360).
- [x] **Slot regions.** No hand-marking needed: all 6 cameras have the same pose relative to their
      5 bays, so the bay footprints were projected from `SmartParkingSceneBuilder.cs` (FOV 36°,
      5 m × 8.8 m bays) as 5 trapezoids in fractions of the image. Checked on all 100 labelled
      training frames: every car falls in its own bay, 0 mismatches.
- [x] **Car to slot.** The car box centre is tested against the 5 trapezoids. A change is written only
      after 2 frames in a row agree (~1 s), so flicker doesn't burn writes.
- [x] Heartbeat per `X-Server` (srv1 → `inference-1`, srv2 → `inference-2`) every 5 s, only for cameras
      that sent a new frame. A camera cut off by an SDN link failure drops out and goes grey.
- [x] The old `parking` debug uploader moved to the end of the notebook (optional, not read by the app).
- [ ] **Run it:** stop the simulator (section 2) → in Unity stop and Play again (picks up the new
      CameraStreamer) → Colab cell 4b → check the app map follows the Unity cars.
- [x] Delete the `parking` collection (done 2026-12-02). If the optional debug uploader at the end of the
      notebook is run, it will re-create it.

## 4. Check end to end

- [ ] Unity Play → the app shows 30 slots, red/green following the Unity cars.
- [ ] `link s1 s3 down` in Mininet → cameras on that path go grey after ~30 s. Once ONOS reroutes
      (dynamic mode), they come back.
- [ ] Watch Firestore write usage: 6 cameras and only status changes should stay far below the
      20k/day free limit.

## Security

- `web/serviceAccount.json` and the Colab key are covered by `.gitignore` (`serviceAccount*.json`).
  Keep it that way.
- The service account key `a430aea0…` was shared during setup. Delete it after the demo and generate
  a new one if needed.

## 5. Multi-lot structure (done 2026-12-02)

Firestore is now per lot: `lots/{lotId}` (layout), `lots/{lotId}/slots/*`, `lots/{lotId}/heartbeats/*`.
The Unity lot is `ntust-main`. Add a lot = add an entry in `web/scripts/layout-config.ts` + `npm run seed`.

- [x] Deploy the new `firestore.rules` (`npx firebase-tools deploy --only firestore:rules --project parksmart-ntust`).
      Until then the app can't read `lots/` ("Missing or insufficient permissions").
- [x] Update the Docker simulator on the server (copy `web/` again, `docker compose up -d --build`) or stop it. (Stopped 2026-12-02.)
      The old version still writes the top-level `slots/` and `heartbeats/`, which the app no longer reads.
- [x] Then remove the old data: `npm run seed -- --remove-legacy`.
