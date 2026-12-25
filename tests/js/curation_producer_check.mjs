// Reads a workspace export written by the reference package (genoarch_curation, through its public API) and prints what the page makes of it, as one JSON line.
// Run by tests/core/test_curation_static.py, which compares this line with the package's own replay and review view. Usage: node tests/js/curation_producer_check.mjs <export.json>
// Everything here is SYNTHETIC. Nothing is read from or written to anywhere else.
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
globalThis.GenoarchCurationViewNoBoot = true;
const C = createRequire(import.meta.url)(path.join(root, "web", "js", "curation.js"));
if (process.argv.length < 3) { console.error("usage: node curation_producer_check.mjs <export.json>"); process.exit(2); }
const data = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const v = C.validateData(data);
const out = { ok: v.ok, errors: v.errors };
if (v.ok) {
  out.states = C.itemStates(data);
  out.actions = Object.fromEntries(data.items.map((it) => [it.item_id, C.allowedActions(out.states[it.item_id])]));
  out.cohort_overlaps = C.cohortOverlaps(data);
  out.replays = data.replay_expect.map((r) => {
    const x = C.replayAt(data, r.as_of, r.policy);
    return { as_of: r.as_of, policy: r.policy, counted: x.counted, pending: x.pending, stale: x.stale, rejected: x.rejected, withdrawn: x.withdrawn, awaiting_endorsement: x.awaiting_endorsement, flags: x.flags };
  });
}
console.log(JSON.stringify(out));
