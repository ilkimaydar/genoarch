// Checks of the pure helpers in web/js/engine.js under Node: no DOM, no network, no clock.
// Usage: node tests/js/pure_check.mjs <scenario> <spec.json>      (prints one JSON object on stdout)
//
// Every scenario loads the engine module (spec.enginePath, default web/js/engine.js) and an index (spec.indexPath) with a calibration
// (spec.calibrationPath or spec.calibration). Nothing is read except those files, and the inputs are the synthetic HPO ids of the mini fixture
// (tests/fixtures/mini) or ids written in the spec itself. The pytest wrappers are tests/js/test_*.py.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";
import { engineText } from "./golden_compat.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, "..", "..");
const require = createRequire(import.meta.url);

function load(spec) {
  const GE = require(spec.enginePath || join(ROOT, "web", "js", "engine.js"));
  let raw = readFileSync(spec.indexPath);
  if (raw[0] === 0x1f && raw[1] === 0x8b) raw = gunzipSync(raw);
  const index = JSON.parse(raw.toString("utf8"));
  const calibration = spec.calibration || (spec.calibrationPath ? JSON.parse(readFileSync(spec.calibrationPath, "utf8")) : {});
  return { GE, index, calibration, engine: new GE.Engine(index, calibration) };
}

const sha256 = (text) => createHash("sha256").update(text).digest("hex");
const SCENARIOS = {};

// The engine-owned result of every patient, as JSON text: its hash must not move when the page helpers are added around the engine.
// The summary keeps the top of both rankings with the full-precision numbers so that a failure says what moved.
SCENARIOS.ranking_snapshot = (spec) => {
  const { engine } = load(spec), out = {};
  for (const p of spec.patients) {
    const res = engine.analyze(p.present, p.absent, p.options || {});
    const text = engineText(res); // without settings.fitted_values (SCOPE02-008); see golden_compat.mjs
    out[p.name] = { sha256: sha256(text), bytes: Buffer.byteLength(text), keys: Object.keys(res),
      diseases: res.diseases.slice(0, 5).map((d) => [d.id, d.score, d.posterior]), genes: res.genes.slice(0, 5).map((g) => [g.symbol, g.posterior]),
      open_world: [res.uncertainty.open_world.p_value, res.uncertainty.open_world.z_max], status: res.status };
  }
  return out;
};

// F10, F11: what pasting `text` would do, given the terms already in the list (`current`: [[id, status], ...]).
SCENARIOS.paste_plans = (spec) => {
  const { GE, engine } = load(spec), out = {};
  for (const c of spec.cases) out[c.name] = GE.planPaste(engine, c.text, new Map(c.current || []), c.opts);
  return out;
};

// F14: the share of the index's diseases that each term is annotated to, and the default share above which a term is called uninformative.
// F13: the permalink helpers. spec.make: [{ name, terms: [{ id, status, input_id? }] }] gives the payload of a list; spec.read: [{ name, payload }] gives what
// readPermalink makes of a payload. spec.roundtrip = { seed, lists, size } draws seeded random lists from the loaded index (random statuses, some entered by an
// alternate id) and checks that every list comes back unchanged from its own payload.
SCENARIOS.permalink = (spec) => {
  const { GE, engine } = load(spec), out = { make: {}, read: {}, max: GE.PERMALINK_MAX };
  for (const c of spec.make || []) out.make[c.name] = GE.permalinkPayload(c.terms);
  for (const c of spec.read || []) out.read[c.name] = GE.readPermalink(engine, c.payload);
  if (spec.roundtrip) {
    const rnd = GE.mulberry32(spec.roundtrip.seed), kb = engine.kb, pool = [];
    for (let i = 0; i < kb.termIds.length; i++) pool.push(i);
    let checked = 0; const failures = [];
    for (let n = 0; n < spec.roundtrip.lists; n++) {
      const size = 1 + Math.floor(rnd() * spec.roundtrip.size), picked = new Map();
      while (picked.size < Math.min(size, pool.length)) { const i = pool[Math.floor(rnd() * pool.length)]; picked.set(kb.termIds[i], i); }
      const terms = Array.from(picked, ([id, i]) => ({ id, name: kb.names[i], status: rnd() < 0.3 ? "absent" : "present", input_id: null }));
      const back = GE.readPermalink(engine, GE.permalinkPayload(terms));
      const want = terms.map((t) => [t.id, t.status]).sort().join("|"), got = back.terms.map((t) => [t.id, t.status]).sort().join("|");
      checked++;
      if (want !== got) failures.push({ want, got, message: back.message });
    }
    out.roundtrip = { checked, failures };
  }
  return out;
};

// F15: the provenance block for the loaded engine, for a server's health reply (spec.health, spec.engineString) and for a server that said nothing.
SCENARIOS.provenance = (spec) => {
  const { GE, engine, index, calibration } = load(spec);
  return { block: GE.provenanceBlock({ engine }), again: GE.provenanceBlock({ engine }), meta: index.meta || {}, calibration, engine_version: GE.ENGINE_VERSION,
    server: GE.provenanceBlock({ health: spec.health, engineString: spec.engineString }), server_silent: GE.provenanceBlock({ engineString: spec.engineString }),
    nothing: GE.provenanceBlock({}), unknown: GE.UNKNOWN };
};

// F20: the pure file helpers. spec.cells: values for csvCell; spec.names: [{ doc, ext }] for downloadName; spec.docs: export documents for resultToCsv;
// spec.texts: [{ name, text }] for readSavedResult; spec.compare: [{ saved, res }] for compareRankings.
SCENARIOS.export_helpers = (spec) => {
  const { GE, engine } = load(spec), out = {};
  out.cells = (spec.cells || []).map((v) => GE.csvCell(v));
  out.names = (spec.names || []).map((c) => GE.downloadName(c.doc, c.ext));
  out.csv = (spec.docs || []).map((doc) => GE.resultToCsv(doc));
  out.read = (spec.texts || []).map((c) => Object.assign({ name: c.name }, GE.readSavedResult(engine, c.text)));
  out.compare = (spec.compare || []).map((c) => GE.compareRankings(c.saved, c.res));
  out.constants = { SAVED_MAX_BYTES: GE.SAVED_MAX_BYTES, SAVED_MAX_TERMS: GE.SAVED_MAX_TERMS, CSV_COLUMNS: GE.CSV_COLUMNS, SUPPORTED: GE.SUPPORTED_SCHEMA_VERSIONS,
    FORMAT: GE.RESULT_FORMAT, SCHEMA_VERSION: GE.SCHEMA_VERSION };
  return out;
};

SCENARIOS.broad_terms = (spec) => {
  const { GE, engine } = load(spec), out = { threshold: GE.broadThreshold(engine), eig_min_ic: engine.settings({}).eig_min_ic, terms: {} };
  for (const id of spec.ids || []) out.terms[id] = GE.broadInfo(engine, id, spec.threshold);
  if (spec.equivalence) { // the stated rule: above the default share if and only if the information content is below eig_min_ic
    const kb = engine.kb, min = out.eig_min_ic; let above = 0, mismatches = [];
    for (let i = 0; i < kb.termIds.length; i++) {
      if (kb.cnt[i] === 0) continue;
      const b = GE.broadInfo(engine, kb.termIds[i]);
      if (b.uninformative) above++;
      if (b.uninformative !== (kb.ic[i] < min)) mismatches.push([kb.termIds[i], b.share, kb.ic[i]]);
    }
    out.equivalence = { above, mismatches: mismatches.slice(0, 5), n_mismatches: mismatches.length };
  }
  return out;
};

// F11: term names or synonyms that more than one term carries (exact match), found by scanning the index.
SCENARIOS.ambiguous_labels = (spec) => {
  const { engine } = load(spec), kb = engine.kb, found = [], seen = new Set();
  for (let i = 0; i < kb.names.length && found.length < (spec.limit || 3); i++) {
    for (const label of [kb.names[i]].concat(kb.synonyms[i])) {
      const key = label.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      const hits = engine.exactTerms(label);
      if (hits.length > 1) { found.push({ label, ids: hits.map((h) => kb.termIds[h.i]), names: hits.map((h) => kb.names[h.i]) }); break; }
    }
  }
  return found;
};

// F11: every term id and label of the index that the fuzz test may use, so the test can check that nothing outside it was added.
SCENARIOS.term_ids = (spec) => {
  const { engine } = load(spec);
  return { ids: engine.kb.termIds.slice(), names: engine.kb.names.slice(), alt: Array.from(engine.kb.altMap.keys()) };
};

// F08, F12: what the search box does with typed input: the cleaned query, the suggestions, the sentence under the box and the pre-highlighted option.
SCENARIOS.typed_queries = (spec) => {
  const { GE, engine } = load(spec);
  return spec.queries.map((q) => {
    const d = GE.describeSearch(engine, q, spec.limit || 12), i = d.info;
    return { query: q, kind: i.kind, text: i.text, status: i.status, negated: i.negated, words: i.words, hits: d.hits.map((h) => h.id), names: d.hits.map((h) => h.name),
      n_diseases: d.hits.map((h) => h.n_diseases), message: d.message, active: d.active };
  });
};

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  process.stdout.write(JSON.stringify(await SCENARIOS[name](spec)));
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
