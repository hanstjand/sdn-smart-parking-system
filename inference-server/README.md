# Inference server

Python + YOLO11n on Kaggle. Receives the newest camera frames from the VM's forwarders, counts the
cars in each slot and writes the results to Firestore in the format of
[../docs/INTEGRATION.md](../docs/INTEGRATION.md).

The four SDN servers srv1–srv4 each get their own GPU, two per notebook:

| Notebook | SDN server | Cameras (Mininet host) | GPU | Port | Firestore heartbeat |
|---|---|---|---|---|---|
| [kaggle_srv1_srv2.ipynb](kaggle_srv1_srv2.ipynb) | srv1 | Lot 1 CAM-A1, A2, B1 (h1–h3) · Lot 2 A1 (h7) | T4 #0 | 8000 | `inference-1` |
| | srv2 | Lot 1 CAM-B2, C1, C2 (h4–h6) · Lot 2 A2 (h8) | T4 #1 | 8001 | `inference-2` |
| [kaggle_srv3_srv4.ipynb](kaggle_srv3_srv4.ipynb) | srv3 | Lot 2 B1 (h9) · Lot 3 A1, A2, B1 (h11–h13) | T4 #0 | 8000 | `inference-3` |
| | srv4 | Lot 2 B2 (h10) · Lot 3 B2, C1, C2 (h14–h16) | T4 #1 | 8001 | `inference-4` |

The two notebooks are the same except `PAIR` in cell 0 (1 = srv1 + srv2, 2 = srv3 + srv4).
Each result goes to the lot of its camera, taken from the Unity camera name: Lot 1 → `lots/ntust-main`,
Lot 2 → `lots/ntust-lot-2`, Lot 3 → `lots/ntust-lot-3`. So when the VM moves a camera to another
server (failover), its results still land in the right lot.

## Setup (once per notebook)

1. Settings → Accelerator → **GPU T4 x2**, and Settings → **Internet on**.
2. **+ Add Input → Upload**: [best.pt](best.pt) (the trained YOLO11n car model, 5.5 MB, in this folder)
   as a private dataset.
3. Firebase key: **Add-ons → Secrets**, secret `FIREBASE_KEY` = the whole service-account JSON,
   attached to the notebook. (Or upload the `*firebase-adminsdk*.json` in the same private dataset.)
   Never commit the key.

## Run

1. Cells 0 → 4b in order:
   - 1: installs ultralytics, FastAPI and `cloudflared`
   - 2: finds `best.pt` and the key
   - 3–4: starts both servers and a public Cloudflare tunnel for each, then **prints the two VM
     commands** (one `cloud_forwarder.py` per server, see [../sdn/README.md](../sdn/README.md))
   - 4b: Firestore writer (slot status + heartbeats), runs in the background
2. **4c**, only if a forwarder shows `Name or service not known`: the tunnel died. Restarts it and
   prints the new commands.
3. **5**: live view of the newest frames with boxes. **6**: saves all results to `/kaggle/working`.

The VM command paths assume the repo is at `~/sdn-smart-parking-system` in the VM; change `VM_DIR`
in cell 4 if it is somewhere else.

## Endpoints (per server)

- `POST /infer`: JPEG body, headers `X-Camera` (Unity camera name), `X-Host`, `X-Server`, `X-Seq`. Answers with the cars found.
- `GET /health`: server name, GPU, model.
- `GET /latest`, `GET /frame/{cam}`, `GET /`: newest result per camera, its frame, and a small status page.

Sample input frames, one per camera, are in [../docs/camera-samples](../docs/camera-samples).

Until the servers run, `npm run simulate` in `web/` writes the same Firestore data for demos.
