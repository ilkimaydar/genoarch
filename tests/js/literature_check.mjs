// Run the pure helpers of web/js/literature.js under Node and print what they return as JSON.
// Usage: node tests/js/literature_check.mjs <spec.json>
// spec: {"records": [...], "filters": [{q, topic, role, free}, ...], "sorts": [[key, dir], ...]}
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const GL = require(join(here, "..", "..", "web", "js", "literature.js"));
const spec = JSON.parse(readFileSync(process.argv[2], "utf8"));
const recs = spec.records;
const ids = (list) => list.map((r) => r.id);

const out = {
  labels: { TOPICS: GL.TOPICS, TOPIC_LABELS: GL.TOPIC_LABELS, ROLES: GL.ROLES, ACCESS_LABELS: GL.ACCESS_LABELS, FREE_ACCESS: GL.FREE_ACCESS },
  links: recs.map((r) => ({ id: r.id, doi: GL.linkUrl("doi", r), pubmed: GL.linkUrl("pubmed", r), pmc: GL.linkUrl("pmc", r), arxiv: GL.linkUrl("arxiv", r),
    title: GL.titleUrl(r), shown: GL.recordLinks(r).map((l) => l.label) })),
  authors: recs.map((r) => ({ id: r.id, first: GL.firstAuthor(r.authors), all: GL.splitAuthors(r.authors) })),
  filters: (spec.filters || []).map((f) => ids(GL.filterRecords(recs, f))),
  sorts: (spec.sorts || []).map(([key, dir]) => ids(GL.sortRecords(recs, key, dir))),
  csv: GL.toCSV(recs),
  ris: GL.toRIS(recs),
  unknown_kind: GL.linkUrl("other", recs[0]),
};
process.stdout.write(JSON.stringify(out));
