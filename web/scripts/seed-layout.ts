// Writes the lot geometry to layout/main and removes slot documents that are no
// longer part of the layout. Slot statuses are written by the inference servers
// (or by `npm run simulate`), not here.
import { COLLECTIONS, LAYOUT_DOC_ID } from "../src/features/parking/types.ts";
import { initDb } from "./lib/admin.ts";
import { buildLayout } from "./lib/build-layout.ts";
import { LOT_CONFIG } from "./layout-config.ts";

const db = initDb();
const layout = buildLayout(LOT_CONFIG);

await db.collection(COLLECTIONS.layout).doc(LAYOUT_DOC_ID).set(layout);

const slotIds = new Set(layout.slots.map((s) => s.id));
const existing = await db.collection(COLLECTIONS.slots).listDocuments();
const orphans = existing.filter((doc) => !slotIds.has(doc.id));
const writer = db.bulkWriter();
for (const doc of orphans) writer.delete(doc);
await writer.close();

const cameras = new Set(layout.slots.map((s) => s.cameraId));
console.log(
  `Seeded "${layout.name}": ${layout.zones.length} zones, ${layout.slots.length} slots, ` +
    `${cameras.size} cameras (${orphans.length} old slot docs removed)`,
);
