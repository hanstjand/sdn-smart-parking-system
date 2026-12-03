# SDN

Mininet topology for the three parking lots: 16 cameras, 5 OpenFlow switches, 4 inference servers.
The code is in [parking_topo.py](parking_topo.py). The ONOS routing application (shortest path,
congestion-aware rerouting, link failover) is not in this repo yet.

## Topology

```mermaid
graph LR
  L1["Lot 1: h1–h6<br/>6 cameras"] --- s1
  L2["Lot 2: h7–h10<br/>4 cameras"] --- s2
  L3["Lot 3: h11–h16<br/>6 cameras"] --- s3
  s1 --- s4
  s1 --- s5
  s2 --- s4
  s2 --- s5
  s3 --- s4
  s3 --- s5
  s4 --- s5
  s4 --- srv1
  s4 --- srv3
  s5 --- srv2
  s5 --- srv4
```

| | Before | Now |
|---|---|---|
| Cameras | 6 (h1–h6) | 16 (h1–h16) |
| Servers | 2 (srv1, srv2) | 4 (srv1–srv4) |
| Switches | 4 | 5: one per lot (s1–s3), two for the servers (s4, s5) |
| Core links | 5 | 7 |

- **One switch per lot.** Lot 1 used to be split over s1 and s2; now all of it is on s1.
- **Two ways out of every lot.** Each lot switch connects to both s4 and s5, so no single core link
  failure cuts off a camera.
- **Servers split over two switches.** If s4 fails, srv2 and srv4 are still reachable, and the other
  way round. Cameras whose own server is gone must then be sent to another server; the topology only
  provides the path.

## Cameras and servers

Each server handles 4 cameras, and each lot's traffic is split evenly over s4 and s5. The Lot 1
assignment is the same as before.

| Lot | Hosts (10.0.0.x = host number) | App camera ids | Default server |
|---|---|---|---|
| Lot 1 (`ntust-main`) | h1–h3 | `cam-01`–`cam-03` | srv1 |
| | h4–h6 | `cam-04`–`cam-06` | srv2 |
| Lot 2 (`ntust-lot-2`) | h7, h8, h9, h10 | `cam-01`, `cam-02`, `cam-03`, `cam-04` | srv1, srv2, srv3, srv4 |
| Lot 3 (`ntust-lot-3`) | h11–h13 | `cam-01`–`cam-03` | srv3 |
| | h14–h16 | `cam-04`–`cam-06` | srv4 |

The default server is a plan: the topology prints it, but the sender or the ONOS app has to apply it.

| Server | IP | Switch |
|---|---|---|
| srv1 | 10.0.0.101 | s4 |
| srv2 | 10.0.0.102 | s5 |
| srv3 | 10.0.0.103 | s4 |
| srv4 | 10.0.0.104 | s5 |

## Switch ports

| Switch | Hosts or servers | Core links |
|---|---|---|
| s1 | 1–6: h1–h6 | 7: s4, 8: s5 |
| s2 | 1–4: h7–h10 | 7: s4, 8: s5 |
| s3 | 1–6: h11–h16 | 7: s4, 8: s5 |
| s4 | 1: srv1, 2: srv3 | 3: s1, 4: s2, 5: s3, 6: s5 |
| s5 | 1: srv2, 2: srv4 | 3: s1, 4: s2, 5: s3, 6: s4 |

Camera and server links are 100 Mbps. Core links are 10 Mbps with 2 ms delay, as before.

## Run

In the ONOS VM, with ONOS running:

```
sudo python parking_topo.py
mininet> pingall
mininet> link s1 s4 down      # Lot 1 must now go through s5
mininet> h1 ping srv1
mininet> link s1 s4 up
```

## What else has to change

- **ONOS app:** s3 and s4 have new roles and the port numbers changed. Update any hard-coded device
  ids, ports or hosts. `link s1 s3 down` from the old demo is now `link s1 s4 down`.
- **Camera sender:** use h7–h16 for the new cameras, and srv3 and srv4 as new targets.
- **Inference:** srv3 and srv4 write the heartbeat docs `inference-3` and `inference-4`. Results must go
  to the right lot, because `cam-01` exists in all three
  (see [../docs/INTEGRATION.md](../docs/INTEGRATION.md)).
- **Unity:** Lots 2 and 3 need their own 10 cameras. Until then h7–h16 have no real frames to send.
