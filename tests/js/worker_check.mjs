// Checks of web/js/worker.js and web/js/progress.js under Node (UX01 F31, F36): no DOM, no network, no clock.
// Usage: node tests/js/worker_check.mjs <scenario> <spec.json>      (prints one JSON object on stdout)
//
// The analysis runs once on this thread (the fallback path of the page) and once in a real second thread (tests/js/worker_host.mjs, node:worker_threads,
// messages by structured clone) with the same bytes, calibration and inputs. The scenarios report both, and the pytest wrappers (test_worker.py) compare them.
// Inputs are the SYNTHETIC HPO ids of the mini fixture (tests/fixtures/mini) or ids written in the spec, or the committed index and the ids of its goldens.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { NodeWebWorker, SilentWorker } from "./worker_host.mjs";
import { engineText } from "./golden_compat.mjs";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const WEB_JS = join(here, "..", "..", "web", "js");
const sha256 = (text) => createHash("sha256").update(text).digest("hex");
const tick = (ms = 0) => new Promise((r) => setTimeout(r, ms));

function modules() {
  return { GE: require(join(WEB_JS, "engine.js")), GP: require(join(WEB_JS, "progress.js")), W: require(join(WEB_JS, "worker.js")) };
}
function load(spec) {
  const { GE, GP, W } = modules();
  const bytes = new Uint8Array(readFileSync(spec.indexPath));
  const calibration = spec.calibration || (spec.calibrationPath ? JSON.parse(readFileSync(spec.calibrationPath, "utf8")) : {});
  return { GE, GP, W, bytes, calibration };
}
const open = (L, extra) => L.GP.openBackend(Object.assign({ GE: L.GE, bytes: L.bytes, calibration: L.calibration }, extra));
const openWorker = (L, extra) => open(L, Object.assign({ WorkerCtor: NodeWebWorker, workerUrl: "js/worker.js" }, extra));

// A byte-exact form of a result: every number as its IEEE-754 bits (so -0, 0 and a changed last digit differ, and NaN is a tag), strings as JSON, and
// objects with their keys in order. Two results that give the same form are the same value; JSON.stringify alone would show NaN and Infinity as null.
const f64 = new Float64Array(1), u64 = new BigUint64Array(f64.buffer);
function canon(v, out) {
  out = out || [];
  if (v === null) out.push("n");
  else if (v === undefined) out.push("u");
  else if (typeof v === "number") { f64[0] = v; out.push(Number.isNaN(v) ? "NaN" : "d" + u64[0].toString(16)); }
  else if (typeof v === "string") out.push("s" + JSON.stringify(v));
  else if (typeof v === "boolean") out.push(v ? "T" : "F");
  else if (Array.isArray(v)) { out.push("[" + v.length); for (const x of v) canon(x, out); out.push("]"); }
  else if (typeof v === "object") { const keys = Object.keys(v); out.push("{" + keys.length); for (const k of keys) { out.push("k" + JSON.stringify(k)); canon(v[k], out); } out.push("}"); }
  else out.push("?" + typeof v);
  return out;
}
const canonHash = (v) => sha256(canon(v).join(","));

// The same summary as the ranking_snapshot scenario of pure_check.mjs, so that one comparison serves the goldens (tests/fixtures/ranking_before_imp10*.json).
function snap(res) {
  const text = engineText(res); // without settings.fitted_values (SCOPE02-008); see golden_compat.mjs
  return { sha256: sha256(text), bytes: Buffer.byteLength(text), keys: Object.keys(res),
    diseases: res.diseases.slice(0, 5).map((d) => [d.id, d.score, d.posterior]), genes: res.genes.slice(0, 5).map((g) => [g.symbol, g.posterior]),
    open_world: [res.uncertainty.open_world.p_value, res.uncertainty.open_world.z_max], status: res.status };
}

const SCENARIOS = {};

// The result of every patient from the main-thread engine and from the worker, byte for byte.
SCENARIOS.equivalence = async (spec) => {
  const L = load(spec), main = await open(L, { forceMain: true }), worker = await openWorker(L);
  const out = { modes: { main: main.mode, worker: worker.mode }, worker_reason: worker.fallbackReason || null, patients: {} };
  for (const p of spec.patients) {
    const a = await main.analyze(p.present, p.absent, p.options || {}), b = await worker.analyze(p.present, p.absent, p.options || {});
    out.patients[p.name] = { main: snap(a), worker: snap(b), same_text: JSON.stringify(a) === JSON.stringify(b), same_bits: canonHash(a) === canonHash(b),
      canon_main: canonHash(a), canon_worker: canonHash(b) };
  }
  main.close(); worker.close();
  return out;
};

// The page's first step of a two-step analysis asks for no random patients. Apart from the open-world test and what follows from it, it must be the
// full analysis: the same ranking, probabilities, evidence, next phenotypes and hypotheses, bit for bit.
SCENARIOS.preview_vs_full = async (spec) => {
  const L = load(spec), worker = await openWorker(L), out = { patients: {} };
  const strip = (r) => {
    const c = JSON.parse(JSON.stringify(r));
    delete c.status; delete c.uncertainty.open_world; delete c.settings.null_samples;
    for (const d of c.diseases) delete d.z_null;
    return c;
  };
  for (const p of spec.patients) {
    const opts = p.options || {}, full = await worker.analyze(p.present, p.absent, opts), prev = await worker.analyze(p.present, p.absent, Object.assign({}, opts, { null_samples: 0 }));
    const differing = Object.keys(full).filter((k) => canonHash(full[k]) !== canonHash(prev[k]));
    out.patients[p.name] = { same_after_strip: canonHash(strip(full)) === canonHash(strip(prev)), differing_top_keys: differing, full_samples: full.uncertainty.open_world.samples,
      preview_samples: prev.uncertainty.open_world.samples, preview_p: prev.uncertainty.open_world.p_value, preview_status: prev.status, full_status: full.status,
      same_ranking: canonHash(full.diseases.map((d) => [d.id, d.score, d.posterior])) === canonHash(prev.diseases.map((d) => [d.id, d.score, d.posterior])) };
  }
  worker.close();
  return out;
};

// The engine the page keeps on its own thread (light) against the full engine: every helper the page calls on it must give the same answer.
SCENARIOS.light_engine = async (spec) => {
  const L = load(spec), { GE } = L;
  const full = new GE.Engine(await GE.decodeIndexBytes(L.bytes), L.calibration), worker = await openWorker(L), light = worker.engine;
  const same = (a, b) => canonHash(a) === canonHash(b);
  const out = { mode: worker.mode, light_kb_keys: Object.keys(light.kb).sort(), checks: {}, mismatches: [], is_engine: light instanceof GE.Engine };
  const check = (name, fa, fb) => {
    const a = fa(full), b = fb(light);
    out.checks[name] = (out.checks[name] || 0) + 1;
    if (!same(a, b)) out.mismatches.push({ name, full: JSON.stringify(a).slice(0, 300), light: JSON.stringify(b).slice(0, 300) });
  };
  const both = (name, f) => check(name, f, f);
  const kb = full.kb, rnd = GE.mulberry32(spec.seed || 7), pick = [];
  for (let n = 0; n < (spec.sample || 300); n++) pick.push(Math.floor(rnd() * kb.termIds.length));
  const labels = [];
  for (const i of pick) {
    both("resolve_id", (e) => e.resolve(kb.termIds[i]));
    both("termLabel", (e) => e.termLabel(i));
    both("broadInfo", (e) => GE.broadInfo(e, kb.termIds[i]));
    both("broadInfo_share", (e) => GE.broadInfo(e, kb.termIds[i], 0.01));
    labels.push(kb.names[i]); if (kb.synonyms[i].length) labels.push(kb.synonyms[i][0]);
  }
  for (const label of labels) {
    both("exactTerms", (e) => e.exactTerms(label));
    both("search_name", (e) => e.search(label, 12));
    both("search_prefix", (e) => e.search(label.slice(0, Math.max(3, label.length >> 1)), 12));
    both("describeSearch", (e) => GE.describeSearch(e, label, 12));
  }
  for (const raw of (spec.ids || []).concat(["HP:9999999", "hp_0001166", "HPO:0000001", "0001166", "garbage", "", "HP:0000118"])) {
    both("resolve_raw", (e) => e.resolve(raw));
    both("describeSearch_id", (e) => GE.describeSearch(e, raw, 12));
  }
  for (const [id] of Array.from(kb.altMap).slice(0, 30)) both("resolve_alt", (e) => e.resolve(id));
  for (const [id] of Array.from(kb.otherTerms).slice(0, 30)) both("resolve_other", (e) => e.resolve(id));
  for (const id of kb.diseaseIds.slice(0, 40)) both("resolveDiseases", (e) => e.resolveDiseases([id, "NO:SUCH"]));
  both("diseaseLabel", (e) => kb.diseaseIds.slice(0, 60).map((_, d) => e.diseaseLabel(d)));
  both("settings", (e) => e.settings({}));
  both("settings_options", (e) => e.settings({ mode: "symmetric", universe: "all", null_samples: 50, beta: 0.4 }));
  both("broadThreshold", (e) => GE.broadThreshold(e));
  both("provenanceBlock", (e) => GE.provenanceBlock({ engine: e }));
  for (const c of spec.pastes || []) both("planPaste", (e) => GE.planPaste(e, c.text, new Map(c.current || []), c.opts));
  if (spec.terms) {
    const terms = spec.terms.map((t) => ({ id: t[0], name: kb.names[kb.termIndex.get(t[0])], status: t[1], input_id: null }));
    both("permalink_roundtrip", (e) => GE.readPermalink(e, GE.permalinkPayload(terms)));
  }
  out.version_equal = full.version === light.version; out.calibration_same = same(full.calibration, light.calibration);
  worker.close();
  return out;
};

// Every way the worker can be unavailable ends on the main thread with the same engine; none of them leaves the page without an analysis.
SCENARIOS.fallbacks = async (spec) => {
  const L = load(spec), out = {};
  const answer = async (name, extra) => {
    const t0 = Date.now(), b = await open(L, extra);
    const res = await b.analyze(spec.present, spec.absent || [], { null_samples: 0 });
    out[name] = { mode: b.mode, reason: b.fallbackReason || null, top: res.diseases[0].id, bits: canonHash(res), ms: Date.now() - t0 };
    b.close();
  };
  const light = L.W.lightOf(new L.GE.Engine(await L.GE.decodeIndexBytes(L.bytes), L.calibration));
  const fake = (reply) => class { // a worker that answers the init message with `reply(msg)` (or nothing)
    constructor() { this.onmessage = null; this.onerror = null; }
    postMessage(m) { const r = reply(m); if (r) setTimeout(() => this.onmessage && this.onmessage({ data: r }), 1); }
    terminate() {}
  };
  await answer("no_worker_global", { WorkerCtor: null });
  await answer("forced_main", { forceMain: true, WorkerCtor: NodeWebWorker });
  await answer("constructor_throws", { WorkerCtor: class { constructor() { throw new Error("blocked by a content security policy"); } } });
  await answer("script_fails_to_load", { WorkerCtor: class { constructor() { this.onerror = null; setTimeout(() => this.onerror && this.onerror({ message: "script not found" }), 3); } postMessage() {} terminate() {} } });
  await answer("real_thread_cannot_read_script", { WorkerCtor: NodeWebWorker, workerUrl: "js/no-such-worker.js" });
  await answer("silent_worker_times_out", { WorkerCtor: SilentWorker, initTimeoutMs: 80 });
  await answer("init_error", { WorkerCtor: fake((m) => (m.type === "init" ? { type: "init-error", message: "decode failed" } : null)) });
  await answer("older_engine_version", { WorkerCtor: fake((m) => (m.type === "init" ? { type: "ready", protocol: L.GP.PROTOCOL, engine_version: "0.0.1", light } : null)) });
  await answer("other_protocol", { WorkerCtor: fake((m) => (m.type === "init" ? { type: "ready", protocol: 99, engine_version: L.GE.ENGINE_VERSION, light } : null)) });
  await answer("malformed_light_part", { WorkerCtor: fake((m) => (m.type === "init" ? { type: "ready", protocol: L.GP.PROTOCOL, engine_version: L.GE.ENGINE_VERSION, light: { nope: 1 } } : null)) });
  // bytes that are not an index: the worker says so, the main thread says so with the page's own sentence
  for (const [name, extra] of [["bad_bytes_main", { forceMain: true }], ["bad_bytes_worker_then_main", { WorkerCtor: NodeWebWorker }]]) {
    try { await open(L, Object.assign({ bytes: new Uint8Array([1, 2, 3, 4]) }, extra)); out[name] = { error: null }; } catch (e) { out[name] = { error: e.message }; }
  }
  return out;
};

// The coalescing rule and the failure paths of the worker side of the page, with a worker driven by hand.
SCENARIOS.queue = async (spec) => {
  const L = load(spec), { GE, GP, W } = L;
  const light = W.lightOf(new GE.Engine(await GE.decodeIndexBytes(L.bytes), L.calibration));
  const make = async () => {
    const w = { sent: [], terminated: false, onmessage: null, onerror: null,
      postMessage(m) { this.sent.push(m); if (m.type === "init") setTimeout(() => this.onmessage({ data: { type: "ready", protocol: GP.PROTOCOL, engine_version: GE.ENGINE_VERSION, light } }), 0); },
      reply(id, result) { this.onmessage({ data: { type: "result", id, result } }); }, fail(id, message) { this.onmessage({ data: { type: "error", id, name: "QueryError", message } }); },
      terminate() { this.terminated = true; } };
    const backend = await open(L, { WorkerCtor: function () { return w; } });
    return { w, backend };
  };
  const out = {}, ids = (w) => w.sent.filter((m) => m.type === "analyze").map((m) => [m.id, m.opts.n]);
  const track = (log, name, p) => p.then((r) => log.push([name, "ok", r.marker]), (e) => log.push([name, "rejected", e.message, !!e.superseded, e.workerErrorName || null]));

  { // one running, one waiting, a newer one takes the place of the waiting one
    const { w, backend } = await make(), log = [];
    out.mode = backend.mode;
    const a = track(log, "A", backend.analyze(["HP:1"], [], { n: 1 })), b = track(log, "B", backend.analyze(["HP:1"], [], { n: 2 })), c = track(log, "C", backend.analyze(["HP:1"], [], { n: 3 }));
    await tick(1);
    out.coalesce = { sent_before_first_reply: ids(w), log_before: log.slice() };
    w.reply(1, { marker: "answer-A" }); await tick(1);
    out.coalesce.sent_after_first_reply = ids(w);
    w.reply(3, { marker: "answer-C" }); await Promise.all([a, b, c]);
    out.coalesce.log = log; out.coalesce.sent_final = ids(w);
    backend.close(); out.coalesce.terminated = w.terminated;
  }
  { // a reply that belongs to no request is ignored; an error reply rejects with the worker's own message
    const { w, backend } = await make(), log = [];
    const a = track(log, "A", backend.analyze(["HP:1"], [], { n: 1 }));
    w.reply(77, { marker: "stray" }); await tick(1);
    w.fail(1, "beta must be >= 0"); await a;
    out.error_reply = log;
    const b = track(log, "B", backend.analyze(["HP:1"], [], { n: 2 })); await tick(1); w.reply(2, { marker: "after-error" }); await b;
    out.after_error = log.slice();
  }
  { // the worker dies: the running and the waiting request reject with a sentence the page can show, and so does every later request
    const { w, backend } = await make(), log = [];
    const a = track(log, "A", backend.analyze(["HP:1"], [], { n: 1 })), b = track(log, "B", backend.analyze(["HP:1"], [], { n: 2 }));
    await tick(1); w.onerror({ message: "boom" }); await Promise.all([a, b]);
    const c = track(log, "C", backend.analyze(["HP:1"], [], { n: 3 })); await c;
    out.died = { log, sent: ids(w) };
  }
  return out;
};

// The message handler of the worker without a worker: what it answers to each message.
SCENARIOS.protocol = async (spec) => {
  const L = load(spec), { GE, W } = L, posted = [];
  const core = W.createCore(GE, (m) => posted.push(m)), out = { protocol: W.PROTOCOL, light_fields: W.LIGHT_FIELDS };
  core.handle({ type: "analyze", id: 5, present: ["HP:0000001"], absent: [], opts: {} });
  core.handle({ type: "ping", id: 6 }); core.handle(null); core.handle({ type: "nonsense" }); core.handle("text");
  out.before_init = posted.splice(0);
  await core.handle({ type: "init", bytes: L.bytes, calibration: L.calibration });
  const ready = posted.splice(0);
  out.init = { types: ready.map((m) => m.type), stages: ready.filter((m) => m.type === "stage").map((m) => m.stage), ready_keys: Object.keys(ready[ready.length - 1]).sort(),
    light_keys: Object.keys(ready[ready.length - 1].light).sort(), engine_version: ready[ready.length - 1].engine_version, protocol: ready[ready.length - 1].protocol,
    n_terms: ready[ready.length - 1].light.termIds.length };
  await core.handle({ type: "init", bytes: L.bytes, calibration: L.calibration });
  out.second_init = posted.splice(0);
  core.handle({ type: "analyze", id: 8, present: spec.present, absent: [], opts: { null_samples: 0 } });
  const r = posted.splice(0);
  out.analyze = { types: r.map((m) => m.type), id: r[0].id, top: r[0].result && r[0].result.diseases[0].id };
  core.handle({ type: "analyze", id: 9, present: ["HP:0000001"], absent: [], opts: { null_samples: 0 } }); // not a phenotype term: the engine says so
  core.handle({ type: "analyze", id: 10, present: spec.present, absent: [], opts: { beta: -1 } });
  out.errors = posted.splice(0).map((m) => [m.type, m.id, m.name, m.message]);
  core.handle({ type: "ping", id: 11 }); out.ping = posted.splice(0);
  const bad = W.createCore(GE, (m) => posted.push(m));
  await bad.handle({ type: "init", bytes: new Uint8Array([9, 9, 9]), calibration: {} });
  out.bad_init = posted.splice(0).map((m) => [m.type, m.stage || m.message]);
  return out;
};

// The download reader against fake responses: bytes, the progress element, the lines said to the live region, and what is left behind.
SCENARIOS.read_body = async () => {
  const { GP } = modules();
  const fakeDoc = () => {
    const els = {};
    for (const id of ["load-progress-box", "load-progress", "load-progress-text"]) els[id] = { id, hidden: true, value: undefined, max: undefined, textContent: "", removed: false, removeAttribute(a) { if (a === "value") { this.value = undefined; this.removed = true; } } };
    return { els, getElementById: (id) => els[id] || null };
  };
  const body = (chunks, failAfter) => {
    let i = 0;
    return { getReader: () => ({ async read() { if (failAfter !== undefined && i === failAfter) throw new Error("connection reset"); return i < chunks.length ? { done: false, value: chunks[i++] } : { done: true, value: undefined }; } }) };
  };
  const mk = (n, size) => Array.from({ length: n }, (_, k) => new Uint8Array(size).fill(k % 251));
  const headers = (h) => ({ get: (k) => { const key = Object.keys(h).find((x) => x.toLowerCase() === String(k).toLowerCase()); return key ? h[key] : null; } });
  const run = async (res, fail) => {
    const doc = fakeDoc(), said = [], seen = [];
    const hooks = { doc, say: (t) => said.push(t) };
    let result = null, error = null;
    const watch = () => seen.push([doc.els["load-progress-box"].hidden, doc.els["load-progress"].value, doc.els["load-progress-text"].textContent]);
    const proxy = { ...res, body: res.body && { getReader: () => { const r = res.body.getReader(); return { async read() { watch(); return r.read(); } }; } } };
    try { const v = await GP.readBody(proxy, hooks); result = v instanceof Uint8Array ? Array.from(v) : { arrayBuffer: v.byteLength }; } catch (e) { error = e.message; }
    return { said, result_length: Array.isArray(result) ? result.length : result, result_sum: Array.isArray(result) ? result.reduce((a, b) => a + b, 0) : null, error,
      box_hidden_at_end: doc.els["load-progress-box"].hidden, values: seen.map((s) => s[1]), box_hidden_during: seen.map((s) => s[0]), last_text: doc.els["load-progress-text"].textContent, fail };
  };
  const out = {};
  const ten = mk(10, 100);
  out.known_total = await run({ headers: headers({ "Content-Length": "1000" }), body: body(ten) });
  out.known_total.expected_sum = ten.reduce((a, c) => a + c.reduce((x, y) => x + y, 0), 0);
  const twelve = mk(12, 100000);
  out.unknown_total = await run({ headers: headers({}), body: body(twelve) });
  out.unknown_total.expected_sum = twelve.reduce((a, c) => a + c.reduce((x, y) => x + y, 0), 0);
  out.encoded = await run({ headers: headers({ "Content-Length": "1000", "Content-Encoding": "gzip" }), body: body(mk(10, 100)) });
  out.identity = await run({ headers: headers({ "Content-Length": "1000", "Content-Encoding": "identity" }), body: body(mk(10, 100)) });
  out.bad_length = await run({ headers: headers({ "Content-Length": "abc" }), body: body(mk(3, 10)) });
  out.zero_length = await run({ headers: headers({ "Content-Length": "0" }), body: body(mk(3, 10)) });
  out.no_headers = await run({ body: body(mk(3, 10)) });
  out.no_body = await run({ headers: headers({}), arrayBuffer: async () => new ArrayBuffer(321) });
  out.broken = await run({ headers: headers({ "Content-Length": "1000" }), body: body(mk(10, 100), 4) });
  out.text = { known: GP.progressText(1450000, 1453740), unknown: GP.progressText(2400000, 0), over: GP.progressText(2000000, 1000000), start: GP.progressText(0, 1453740) };
  out.expected = { none: GP.expectedBytes(null), plain: GP.expectedBytes({ headers: headers({ "Content-Length": "12" }) }) };
  return out;
};

// The build identifier: what a build-time file may say, and what the page does with anything else.
SCENARIOS.build_info = async () => {
  const { GP } = modules();
  const out = { from: {}, read: {} };
  const sample = { good: { format: "genoarch-build", commit: "0123456789abcdef0123456789abcdef01234567" }, short: { commit: "abcdef1" }, upper: { commit: "ABCDEF12" }, spaced: { commit: " abcdef12 " },
    too_short: { commit: "abcdef" }, too_long: { commit: "a".repeat(41) }, not_hex: { commit: "ghijklm" }, number: { commit: 1234567 }, empty: {}, array: [], string: "abcdef1", null: null, injection: { commit: "abc1234<img src=x onerror=1>" } };
  for (const [k, v] of Object.entries(sample)) out.from[k] = GP.buildFrom(v);
  const doc = (text) => ({ getElementById: (id) => (id === "ga-build" && text !== undefined ? { textContent: text } : null) });
  const ok = (j) => async () => ({ ok: true, json: async () => j }), calls = [];
  const traced = (f) => async (url, init) => { calls.push([url, init]); return f(url, init); };
  out.read.fetched = await GP.readBuild({ doc: doc(), fetch: traced(ok(sample.good)) });
  out.read.not_found = await GP.readBuild({ doc: doc(), fetch: traced(async () => ({ ok: false, status: 404, json: async () => ({}) })) });
  out.read.network_error = await GP.readBuild({ doc: doc(), fetch: traced(async () => { throw new TypeError("Failed to fetch"); }) });
  out.read.not_json = await GP.readBuild({ doc: doc(), fetch: traced(async () => ({ ok: true, json: async () => { throw new SyntaxError("Unexpected token <"); } })) });
  out.read.no_fetch = await GP.readBuild({ doc: doc() });
  const before = calls.length;
  out.read.local_page = await GP.readBuild({ doc: doc(), fetch: traced(ok(sample.good)), local: true });
  out.read.local_made_no_request = calls.length === before;
  out.read.embedded = await GP.readBuild({ doc: doc(JSON.stringify(sample.good)), fetch: traced(ok(sample.short)) });
  out.read.embedded_broken = await GP.readBuild({ doc: doc("{not json"), fetch: traced(ok(sample.good)) });
  out.read.embedded_empty_then_fetch = await GP.readBuild({ doc: doc("  "), fetch: traced(ok(sample.short)) });
  out.calls = calls.map((c) => c[0]);
  out.call_init = calls[0][1];
  return out;
};

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  const out = await SCENARIOS[name](spec);
  process.stdout.write(JSON.stringify(out), () => process.exit(0)); // worker threads are ended with the process
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
