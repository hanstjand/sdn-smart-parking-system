# Inference server

Python + YOLO11n. Receives camera frames over the SDN network, decides which slots are occupied,
and writes the results to Firestore.

Not implemented yet. The data it must write is defined in
[../docs/INTEGRATION.md](../docs/INTEGRATION.md), including a Python example.
Until it exists, `npm run simulate` in `web/` writes the same data for demos.
