# Camera samples

One frame from each of the 16 Unity slot cameras, exactly as the game streams them to the VM:
960 × 270 JPEG (quality 80, about 25–36 KB), one camera per row of 5 parking bays, left to right.

![All 16 cameras](all_16_cameras.jpg)

| File | Mininet host | Unity camera | Lot (Firestore) | App camera | Slots | Default server |
|---|---|---|---|---|---|---|
| `h01_lot1_A1.jpg` | h1 | CAM-A1 | `ntust-main` | `cam-01` | A01–A05 | srv1 |
| `h02_lot1_A2.jpg` | h2 | CAM-A2 | `ntust-main` | `cam-02` | A06–A10 | srv1 |
| `h03_lot1_B1.jpg` | h3 | CAM-B1 | `ntust-main` | `cam-03` | B01–B05 | srv1 |
| `h04_lot1_B2.jpg` | h4 | CAM-B2 | `ntust-main` | `cam-04` | B06–B10 | srv2 |
| `h05_lot1_C1.jpg` | h5 | CAM-C1 | `ntust-main` | `cam-05` | C01–C05 | srv2 |
| `h06_lot1_C2.jpg` | h6 | CAM-C2 | `ntust-main` | `cam-06` | C06–C10 | srv2 |
| `h07_lot2_A1.jpg` | h7 | Lot2 A1 | `ntust-lot-2` | `cam-01` | A01–A05 | srv1 |
| `h08_lot2_A2.jpg` | h8 | Lot2 A2 | `ntust-lot-2` | `cam-02` | A06–A10 | srv2 |
| `h09_lot2_B1.jpg` | h9 | Lot2 B1 | `ntust-lot-2` | `cam-03` | B01–B05 | srv3 |
| `h10_lot2_B2.jpg` | h10 | Lot2 B2 | `ntust-lot-2` | `cam-04` | B06–B10 | srv4 |
| `h11_lot3_A1.jpg` | h11 | Lot3 A1 | `ntust-lot-3` | `cam-01` | A01–A05 | srv3 |
| `h12_lot3_A2.jpg` | h12 | Lot3 A2 | `ntust-lot-3` | `cam-02` | A06–A10 | srv3 |
| `h13_lot3_B1.jpg` | h13 | Lot3 B1 | `ntust-lot-3` | `cam-03` | B01–B05 | srv3 |
| `h14_lot3_B2.jpg` | h14 | Lot3 B2 | `ntust-lot-3` | `cam-04` | B06–B10 | srv4 |
| `h15_lot3_C1.jpg` | h15 | Lot3 C1 | `ntust-lot-3` | `cam-05` | C01–C05 | srv4 |
| `h16_lot3_C2.jpg` | h16 | Lot3 C2 | `ntust-lot-3` | `cam-06` | C06–C10 | srv4 |

Useful for testing the inference server without Unity or the VM, e.g.
`curl --data-binary @h01_lot1_A1.jpg -H "X-Camera: CAM-A1 A01-A05" https://<tunnel>/infer`
If cell 4b is running, that frame is written to Firestore like a real one, so do this outside a demo.

To capture new ones: Unity → Play → menu **Smart Parking → Save Camera Samples**
(saves to `<Unity project>/CameraSamples/`).
