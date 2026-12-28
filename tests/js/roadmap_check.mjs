// Run the pure helpers of web/js/roadmap.js under Node and print what they return as JSON.
// Usage: node tests/js/roadmap_check.mjs <spec.json>
// spec: {"doc": <roadmap.json content>, "filters": [{phase, status}, ...], "counts": [[shown, total], ...]}
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const GR = require(join(here, "..", "..", "web", "js", "roadmap.js"));
const spec = JSON.parse(readFileSync(process.argv[2], "utf8"));
const doc = spec.doc;
const rows = doc.rows;
const ids = (list) => list.map((r) => r.id);

const out = {
  statuses: GR.STATUSES,
  statusText: rows.map((r) => GR.statusText(r)),
  specText: rows.map((r) => GR.specText(r)),
  summary: GR.summaryText(rows),
  summaryOfNone: GR.summaryText([]),
  filters: (spec.filters || []).map((f) => ids(GR.filterRows(rows, f))),
  filterWithoutArgument: ids(GR.filterRows(rows)),
  countBy: { status: GR.countBy(rows, "status"), phase: GR.countBy(rows, "phase"), release: GR.countBy(rows, "release") },
  countText: (spec.counts || []).map(([shown, total]) => GR.countText(shown, total)),
  captions: (spec.filters || []).map((f) => GR.captionText(doc, f)),
  phaseLabels: doc.phases.map((p) => GR.phaseLabel(doc.phases, p.id)),
  unknownPhase: GR.phaseLabel(doc.phases, "zzz"),
};
process.stdout.write(JSON.stringify(out));
