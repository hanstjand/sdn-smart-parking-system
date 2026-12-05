# SDN

Everything that runs in the ONOS VM: the Mininet topology for the three lots, the routing app, and
the pipeline that carries Unity camera frames over the SDN network to the cloud inference servers
(see [../inference-server](../inference-server)).

```
Unity (Windows)                          ONOS VM (this folder)                                   Kaggle
Lot 1 CAM-A1..C2   --5001..5006--> h1..h6   -- s1 --+                  +-- s4 -- srv1 --+
Lot 2 Lot2 A1..B2  --5007..5010--> h7..h10  -- s2 --+-- every lot  ----+-- s5 -- srv2 --+-- cloud_forwarder --HTTPS--> YOLO11n
Lot 3 Lot3 A1..C2  --5011..5016--> h11..h16 -- s3 --+   switch to      +-- s6 -- srv3 --+   (one per server)          -> Firestore
                                                        every server   +-- s7 -- srv4 --+
                                                        switch         (ring s4-s5-s6-s7-s4)
```

Illustrated topology and rules, with an interactive simulator: [../docs/network-rules.html](../docs/network-rules.html)
(open it in a browser).

What the cameras send: [../docs/camera-samples](../docs/camera-samples) (one 960 × 270 frame per camera).

## Files

| File | Runs | Role |
|---|---|---|
| [parking_topo.py](parking_topo.py) | terminal 1, `sudo` | Mininet topology v3: h1–h16, s1–s7, srv1–srv4 |
| [start_unity.py](start_unity.py) | terminal 2, `sudo` | One command for the rest: host discovery → ONOS `fwd` off → router → reachability check → 4 receivers → relay |
| [sdn_router.py](sdn_router.py), [onos_rest.py](onos_rest.py) | started by `start_unity.py` | Routing app over ONOS REST: shortest path, congestion-aware rerouting, link failover |
| [run_router.py](run_router.py) | started by `start_unity.py` | Runs `sdn_router.py` against `--onos IP` with srv1–srv4 and batched start-up installs |
| [image_receiver.py](image_receiver.py) | started by `start_unity.py`, inside srv1–srv4 | HTTP `POST /upload`, checks SHA-256, keeps only the 3 newest frames per camera (`--keep`) |
| [unity_relay.py](unity_relay.py) | started by `start_unity.py` | Unity TCP ports 5001–5016 → uploads from inside h1–h16; server failover |
| [cloud_forwarder.py](cloud_forwarder.py) | terminals 3–6, one per server | Newest frame of each camera → Kaggle `/infer` |

`start_unity.py` expects all of these in the same folder. Received frames go to `unity_rx/` here
(ignored by git).

## Topology (v3)

1. Two switch layers: lot switches s1–s3 (cameras) and server switches s4–s7 (one server each).
2. Every lot switch connects to every server switch (3 × 4 = 12 links).
3. The server switches form a ring s4–s5–s6–s7–s4 (4 links), so a detour is one hop longer:
   if s1–s4 fails, s1 → s5 → s4. No links between lot switches.
4. Every host connects to exactly one switch.

Camera and server links are 100 Mbps; core links are 10 Mbps with 2 ms delay.

| Switch | Hosts or servers | Core links |
|---|---|---|
| s1 | 1–6: h1–h6 | 7: s4, 8: s5, 9: s6, 10: s7 |
| s2 | 1–4: h7–h10 | 7: s4, 8: s5, 9: s6, 10: s7 |
| s3 | 1–6: h11–h16 | 7: s4, 8: s5, 9: s6, 10: s7 |
| s4 | 1: srv1 | 2: s1, 3: s2, 4: s3, 5: s5, 6: s7 |
| s5 | 1: srv2 | 2: s1, 3: s2, 4: s3, 5: s6, 6: s4 |
| s6 | 1: srv3 | 2: s1, 3: s2, 4: s3, 5: s7, 6: s5 |
| s7 | 1: srv4 | 2: s1, 3: s2, 4: s3, 5: s4, 6: s6 |

Ring ports: 5 → next server switch, 6 → previous one.

## Rules

1. **Every camera has its own server**, 4 cameras each, so all 4 GPUs work all the time.
2. **A link breaks:** `sdn_router.py` detours to the **same** server.
3. **A server can't be reached** (server, its link or its switch down): `unity_relay.py` moves its
   cameras to the reachable server with the fewest cameras, and moves them back when it returns.
   The cloud writer takes the lot from the camera name, so any server can serve any lot.

| Cameras | Unity cameras | Default server | Kaggle |
|---|---|---|---|
| Lot 1 h1–h3, Lot 2 h7 | CAM-A1, A2, B1, Lot2 A1 | srv1 (s4) | notebook 1, GPU 0 → `inference-1` |
| Lot 1 h4–h6, Lot 2 h8 | CAM-B2, C1, C2, Lot2 A2 | srv2 (s5) | notebook 1, GPU 1 → `inference-2` |
| Lot 2 h9, Lot 3 h11–h13 | Lot2 B1, Lot3 A1, A2, B1 | srv3 (s6) | notebook 2, GPU 0 → `inference-3` |
| Lot 2 h10, Lot 3 h14–h16 | Lot2 B2, Lot3 B2, C1, C2 | srv4 (s7) | notebook 2, GPU 1 → `inference-4` |

Firestore: Lot 1 → `lots/ntust-main`, Lot 2 → `lots/ntust-lot-2`, Lot 3 → `lots/ntust-lot-3`.

## Run

Copy this folder to the VM (e.g. `~/sdn-smart-parking-system/sdn`, the path the Kaggle notebooks
print). ONOS must be running (`onos-parking` container, REST on 127.0.0.1:8181).

**Terminal 1:** topology
```bash
cd ~/sdn-smart-parking-system/sdn
sudo mn -c
sudo python parking_topo.py            # ONOS on 127.0.0.1:6653; --ip <addr> for another controller
```

**Terminal 2:** router, receivers and relay
```bash
cd ~/sdn-smart-parking-system/sdn
sudo python3 start_unity.py --onos 127.0.0.1                   # dynamic routing (default)
sudo python3 start_unity.py --onos 127.0.0.1 --mode static     # baseline
```
Wait for `READY`, then start Unity (Play, or `ParkingSimulation.exe` with the VM's IP in `vm_ip.txt`).
Ctrl-C stops everything; the router removes its rules and leaves ONOS `fwd` off.

**Terminals 3–6:** one forwarder per server. Run the two Kaggle notebooks first (cells 0 → 4b); each
prints two commands like this one, copy them as printed:
```bash
mkdir -p ~/rx_srv1 && ln -sfn ~/sdn-smart-parking-system/sdn/unity_rx/srv1 ~/rx_srv1/srv1
cd ~/sdn-smart-parking-system/sdn && python3 cloud_forwarder.py https://xxxx.trycloudflare.com \
    --rx ~/rx_srv1 --log /tmp/cloud_srv1.jsonl --insecure
```
`--insecure` is needed because the VM's clock and CA certificates are old. If a forwarder shows
`Name or service not known`, the tunnel died: run cell 4c in that notebook and restart the forwarder
with the new URL.

**ONOS GUI** (in the VM): `http://127.0.0.1:8181/onos/ui`, login `onos` / `rocks`.

## Demos (in `mininet>`)

| Command | What happens | Where to see it |
|---|---|---|
| `link s1 s4 down` | Lot 1 → srv1 detours s1 → s5 → s4 | `/tmp/router.out`, ONOS GUI |
| `link s1 s4 up` | back to the direct link | |
| `link s4 srv1 down` | h1–h3, h7 move to other servers (FAILOVER) | `/tmp/unity_relay.out` |
| `link s4 srv1 up` | they move back (BACK) | |

## Logs

- `/tmp/router.out`, `/tmp/router.jsonl`: routing decisions, link utilisation, moves
- `/tmp/unity_relay.out`, `/tmp/unity_relay.jsonl`: per-upload latency, Mbps, failover
- `/tmp/rx_srv1.jsonl` … `/tmp/rx_srv4.jsonl`: receiver side, hash check
- `/tmp/cloud_srv1.jsonl` … `/tmp/cloud_srv4.jsonl`: cloud results per camera

The `/tmp` logs keep growing while the pipeline runs (about 0.4 GB after our test days); a VM
reboot clears them. Frames don't pile up, because the receivers keep only the newest 3 per camera.

## Notes

- The VM has Python 3.5; every script here is 3.5-compatible. Inference runs on Kaggle.
- Unity sends 2 frames/s per camera at 960×270 (~30–50 KB): about 10 Mbps in total.
