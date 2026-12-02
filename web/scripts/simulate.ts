// Stands in for the inference servers so the app can be demoed without the
// Unity → SDN → YOLO pipeline. Writes exactly what a real inference server
// would (see docs/INTEGRATION.md). Type `help` while it runs.
//
//   --interval <s>    seconds between ticks (default 3)
//   --rate <r>        roughly the share of slots that change per tick (default 0.02)
//   --profile <p>     "constant" (hold --occupancy) or "daily" (follow a weekday curve)
//   --occupancy <o>   target occupancy for the constant profile (default 0.7)
//   --tz <zone>       time zone of the lot for the daily profile (default Asia/Taipei)
//   --lot <id>        which lot to simulate (default: the first lot in layout-config.ts)
//   --server <id>     heartbeat document id (default "simulator")
import { createInterface } from "node:readline";
import { parseArgs } from "node:util";
import { FieldValue } from "firebase-admin/firestore";
import { paths, type Layout, type SlotStatus } from "../src/features/parking/types.ts";
import { DEFAULT_LOT_ID } from "./layout-config.ts";
import { initDb } from "./lib/admin.ts";
import { dailyOccupancy, nextStatus } from "./lib/traffic.ts";

const { values: args } = parseArgs({
  options: {
    interval: { type: "string", default: "3" },
    rate: { type: "string", default: "0.02" },
    profile: { type: "string", default: "constant" },
    occupancy: { type: "string", default: "0.7" },
    tz: { type: "string", default: "Asia/Taipei" },
    server: { type: "string", default: "simulator" },
    lot: { type: "string", default: DEFAULT_LOT_ID },
  },
});
const intervalMs = Number(args.interval) * 1000;
const rate = Number(args.rate);
const target = () => (args.profile === "daily" ? dailyOccupancy(new Date(), args.tz) : Number(args.occupancy));

const db = initDb();
const lotId = args.lot;
const layoutSnap = await db.doc(paths.lot(lotId)).get();
if (!layoutSnap.exists) {
  console.error(`No layout found for lot "${lotId}". Add it to scripts/layout-config.ts and run "npm run seed".`);
  process.exit(1);
}
const layout = layoutSnap.data() as Layout;
const cameras = [...new Set(layout.slots.map((s) => s.cameraId))].sort();
const zoneIds = layout.zones.map((z) => z.id);
const slotsRef = db.collection(paths.slots(lotId));
const heartbeatRef = db.collection(paths.heartbeats(lotId)).doc(args.server);

const state = new Map<string, SlotStatus>();
const down = new Set<string>();

const confidence = () => Math.round((0.85 + Math.random() * 0.14) * 100) / 100;

async function write(changedIds: string[]) {
  const writer = db.bulkWriter();
  for (const id of changedIds) {
    writer.set(slotsRef.doc(id), {
      status: state.get(id),
      confidence: confidence(),
      updatedAt: FieldValue.serverTimestamp(),
    });
  }
  const alive = cameras.filter((c) => !down.has(c));
  writer.set(
    heartbeatRef,
    { cameras: Object.fromEntries(alive.map((c) => [c, FieldValue.serverTimestamp()])), updatedAt: FieldValue.serverTimestamp() },
    { merge: true },
  );
  await writer.close();
}

function freeCount() {
  return [...state.values()].filter((s) => s === "empty").length;
}

function setZone(zone: string, status: SlotStatus): string[] {
  const slots = layout.slots.filter((s) => (zone === "all" || s.zoneId === zone) && !down.has(s.cameraId));
  for (const s of slots) state.set(s.id, status);
  return slots.map((s) => s.id);
}

async function tick() {
  const goal = target();
  const changed: string[] = [];
  for (const slot of layout.slots) {
    if (down.has(slot.cameraId)) continue;
    const current = state.get(slot.id)!;
    const next = nextStatus(current, goal, rate);
    if (next === current) continue;
    state.set(slot.id, next);
    changed.push(slot.id);
  }
  await write(changed);
  const offline = down.size ? ` | offline: ${[...down].join(", ")}` : "";
  console.log(
    `${new Date().toLocaleTimeString()}  ${changed.length} changed | free ${freeCount()}/${layout.slots.length} | target ${Math.round(goal * 100)}%${offline}`,
  );
}

// Continue from what is already in Firestore, so a restart doesn't reshuffle the lot.
const existing = await slotsRef.get();
for (const doc of existing.docs) {
  const status = doc.get("status");
  if (status === "empty" || status === "occupied") state.set(doc.id, status);
}
const missing = layout.slots.filter((s) => !state.has(s.id)).map((s) => s.id);
for (const id of missing) state.set(id, Math.random() < target() ? "occupied" : "empty");
await write(missing);
console.log(
  `Simulating lot ${lotId}: ${layout.slots.length} slots on ${cameras.length} cameras every ${args.interval}s ` +
    `(profile ${args.profile}, ${missing.length} slots initialised). Type "help" for commands.`,
);

let timer = setInterval(() => void tick().catch(console.error), intervalMs);

const HELP = `Commands:
  down <cam>          stop a camera's updates (its slots turn grey in the app after 30 s), e.g. down cam-03
  up <cam|all>        bring camera(s) back
  fill <zone|all>     mark every slot in a zone as occupied, e.g. fill A (drifts back to the target over time)
  free <zone|all>     mark every slot in a zone as empty
  pause / resume      stop / restart changes (heartbeats stop too, so everything turns grey)
  status              show free slots and offline cameras
  quit`;

const rl = createInterface({ input: process.stdin });
rl.on("line", (line) => {
  const [cmd, rawArg = ""] = line.trim().split(/\s+/);
  const arg = rawArg.startsWith("cam-") ? rawArg : rawArg.toUpperCase();
  switch (cmd) {
    case "down":
      if (!cameras.includes(arg)) return console.log(`Unknown camera. Cameras: ${cameras[0]} … ${cameras.at(-1)}`);
      down.add(arg);
      return console.log(`${arg} offline`);
    case "up":
      if (rawArg === "all") down.clear();
      else down.delete(arg);
      return console.log(`offline: ${[...down].join(", ") || "none"}`);
    case "fill":
    case "free": {
      const zone = rawArg === "all" ? "all" : arg;
      if (zone !== "all" && !zoneIds.includes(zone)) return console.log(`Unknown zone. Zones: ${zoneIds.join(", ")}`);
      const ids = setZone(zone, cmd === "fill" ? "occupied" : "empty");
      return void write(ids).then(() => console.log(`${ids.length} slots → ${cmd === "fill" ? "occupied" : "empty"}`));
    }
    case "pause":
      clearInterval(timer);
      return console.log("paused");
    case "resume":
      clearInterval(timer);
      timer = setInterval(() => void tick().catch(console.error), intervalMs);
      return console.log("resumed");
    case "status":
      return console.log(`free ${freeCount()}/${layout.slots.length} | offline: ${[...down].join(", ") || "none"}`);
    case "quit":
    case "exit":
      process.exit(0);
    case "":
      return;
    default:
      console.log(HELP);
  }
});
