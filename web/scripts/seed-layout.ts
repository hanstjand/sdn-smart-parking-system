// Writes every lot in layout-config.ts to `lots/{lotId}` and removes slot documents
// that are no longer part of their lot's layout. Slot statuses are written by the
// inference servers (or by `npm run simulate`), not here.
//
//   --remove-legacy   also delete the old single-lot data (top-level layout/, slots/,
//                     heartbeats/) from before the multi-lot structure
import { parseArgs } from "node:util";
import { LOT_ID_PATTERN, LOTS_COLLECTION, paths } from "../src/features/parking/types.ts";
import { initDb } from "./lib/admin.ts";
import { buildLayout } from "./lib/build-layout.ts";
import { LOTS } from "./layout-config.ts";

const { values: args } = parseArgs({ options: { "remove-legacy": { type: "boolean", default: false } } });

const bad = Object.keys(LOTS).filter((id) => !LOT_ID_PATTERN.test(id));
if (bad.length) {
  console.error(`Invalid lot id(s): ${bad.join(", ")}. Use lowercase letters, digits and dashes.`);
  process.exit(1);
}

const db = initDb();

for (const [lotId, config] of Object.entries(LOTS)) {
  const layout = buildLayout(config);
  await db.doc(paths.lot(lotId)).set(layout);

  const slotIds = new Set(layout.slots.map((s) => s.id));
  const existing = await db.collection(paths.slots(lotId)).listDocuments();
  const orphans = existing.filter((doc) => !slotIds.has(doc.id));
  const writer = db.bulkWriter();
  for (const doc of orphans) writer.delete(doc);
  await writer.close();

  const cameras = new Set(layout.slots.map((s) => s.cameraId));
  console.log(
    `Seeded ${lotId} "${layout.name}": ${layout.zones.length} zones, ${layout.slots.length} slots, ` +
      `${cameras.size} cameras (${orphans.length} old slot docs removed)`,
  );
}

// Lots in Firestore that are no longer in the config are left alone (they may hold data
// someone still wants), but the app will keep listing them until they are deleted.
const unknown = (await db.collection(LOTS_COLLECTION).listDocuments()).filter((d) => !(d.id in LOTS));
if (unknown.length) {
  console.warn(`Not in layout-config.ts (still shown in the app): ${unknown.map((d) => d.id).join(", ")}`);
}

const LEGACY = ["layout", "slots", "heartbeats"];
if (args["remove-legacy"]) {
  for (const name of LEGACY) await db.recursiveDelete(db.collection(name));
  console.log(`Removed old single-lot collections: ${LEGACY.join(", ")}`);
} else {
  const present = [];
  for (const name of LEGACY) if ((await db.collection(name).limit(1).get()).size) present.push(name);
  if (present.length) {
    console.log(`Old single-lot data still present (${present.join(", ")}); the app no longer reads it. ` +
      "Remove it with `npm run seed -- --remove-legacy`.");
  }
}
