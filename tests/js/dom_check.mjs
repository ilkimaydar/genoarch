// DOM checks for web/index.html + web/js/*.js under jsdom.
// Usage: node tests/js/dom_check.mjs <scenario> <spec.json>      (prints one JSON object on stdout)
//
// jsdom is NOT a dependency of this repository. Install it outside the tree, for example
//   npm install --prefix /tmp/imp08_jsdom jsdom
// and point GENOARCH_JSDOM_PREFIX at that prefix (default /tmp/imp08_jsdom). The pytest wrappers (tests/js/test_dom_*.py,
// tests/js/test_calibration_guard.py) skip with a message when jsdom is absent.
//
// The page is booted from the real web/index.html and web/js/*.js. Only the network is replaced: fetch() serves the files named in the
// spec (a small synthetic index for speed, the committed method card, a calibration variant), and clipboard writes are captured.
// Nothing leaves the process, and no real patient data is used (the terms are HPO ids of the synthetic mini fixture).
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { NodeWebWorker, SlowWorker } from "./worker_host.mjs";

const require = createRequire(import.meta.url);
const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, "..", "..");
const WEB = join(ROOT, "web");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function jsdomModule() {
  const prefix = process.env.GENOARCH_JSDOM_PREFIX || "/tmp/imp08_jsdom";
  return createRequire(join(prefix, "noop.js"))("jsdom");
}

function response(body, status) {
  return new Response(body, { status: status === undefined ? 200 : status });
}

// What data/calibration.json looks like to the page: "ok" (the committed file), "ok_body" (spec.calibrationBody as JSON), "missing" (HTTP 404),
// "network" (fetch rejects), "not_json" (200 with a non-JSON body), "body" (spec.calibrationBody sent as given).
function calibrationResponse(spec) {
  const kind = spec.calibration || "ok";
  if (kind === "ok") return response(readFileSync(join(WEB, "data", "calibration.json")));
  if (kind === "ok_body") return response(JSON.stringify(spec.calibrationBody));
  if (kind === "missing") return response("not found", 404);
  if (kind === "network") throw new TypeError("Failed to fetch");
  if (kind === "not_json") return response("<!doctype html><title>x</title>", 200);
  if (kind === "body") return response(spec.calibrationBody, 200);
  throw new Error("unknown calibration kind " + kind);
}

// F31: the index as a stream in spec.chunks pieces, spec.delayMs apart, with the Content-Length header when spec.length is true.
function progressResponse(buf, p) {
  const n = p.chunks || 5, size = Math.ceil(buf.length / n);
  let at = 0;
  const stream = new ReadableStream({ async pull(controller) {
    if (at >= buf.length) { controller.close(); return; }
    await sleep(p.delayMs || 40);
    controller.enqueue(new Uint8Array(buf.subarray(at, at + size))); at += size;
  } });
  const headers = p.length === false ? {} : { "Content-Length": String(buf.length) };
  if (p.encoding) headers["Content-Encoding"] = p.encoding;
  return new Response(stream, { status: 200, headers });
}

// F31: the Worker the page gets. true: web/js/worker.js in a second thread. "throws": the constructor is refused (a content security policy, a file: page).
// "slow": as true, but the answer to an analysis with random patients comes back 600 ms late. "script_error": the worker script cannot be loaded. "missing": the worker thread cannot read its script. Without spec.workers, jsdom has no Worker at all.
function workerFor(kind) {
  if (kind === "slow") return SlowWorker;
  if (kind === "throws") return class { constructor() { throw new Error("The operation is insecure."); } };
  if (kind === "script_error") return class { constructor() { setTimeout(() => this.onerror && this.onerror({ message: "script error" }), 5); } postMessage() {} terminate() {} };
  if (kind === "missing") return class extends NodeWebWorker { constructor() { super("js/no-such-worker.js"); } };
  return NodeWebWorker;
}

async function bootPage(spec) {
  const { JSDOM, VirtualConsole, requestInterceptor } = jsdomModule();
  let html = readFileSync(join(WEB, "index.html"), "utf8");
  // F22: a host that serves the API opts in with this tag; the scenarios that stub a health reply stand in for such a host (spec.noServerTag leaves it out).
  if (spec.health && !spec.noServerTag) html = html.replace("<head>", '<head>\n<meta name="genoarch-server" content="detect">');
  // F36: the single-file build embeds the build identifier as <script type="application/json" id="ga-build">; spec.embedBuild is its text.
  if (spec.embedBuild !== undefined) html = html.replace('<script src="js/engine.js">', `<script type="application/json" id="ga-build">${spec.embedBuild}</script>\n<script src="js/engine.js">`);
  const errors = [], requests = [], clipboard = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  vc.on("error", (...a) => errors.push(a.map(String).join(" ")));
  // Sub-resource loading of the page itself (its three scripts and the stylesheet) is answered from web/ and nothing else is reachable:
  // every other request is answered with an empty 404 by this interceptor, so no socket is ever opened.
  const intercept = requestInterceptor((request) => {
    const m = new URL(request.url).pathname.match(/\/(js\/[a-z0-9]+\.js|css\/app\.css)$/);
    if (m && (spec.blockScripts || []).includes(m[1])) return new Response("not found", { status: 404 }); // F31: a script that does not load (the page must still work)
    if (m) {
      const type = m[1].endsWith(".js") ? "application/javascript" : "text/css";
      return new Response(readFileSync(join(WEB, m[1])), { status: 200, headers: { "Content-Type": type } });
    }
    return new Response("not found", { status: 404 });
  });
  const files = { "data/index.json.gz": spec.indexPath };
  let serverEngine = null; // an engine of this process standing in for the API server, made on first use
  const fakeFetch = async (url, init) => {
    const u = String(url).replace(/^https?:\/\/[^/]+\//, "").split(/[?#]/)[0];
    requests.push(u);
    if (u === "health" && spec.health) return response(JSON.stringify(spec.health));
    if (u === "analyze" && spec.health) { // what the API returns: the engine result without the fields its response model does not declare (status)
      const GE = require(join(WEB, "js", "engine.js"));
      if (!serverEngine) serverEngine = new GE.Engine(await GE.decodeIndexBytes(readFileSync(spec.indexPath)), JSON.parse(readFileSync(join(WEB, "data", "calibration.json"), "utf8")));
      const body = JSON.parse(init.body), r = serverEngine.analyze(body.present, body.absent, body);
      delete r.status; r.engine = spec.serverEngine || r.engine;
      return response(JSON.stringify(r));
    }
    if (u === "data/build-info.json") return spec.buildBody === undefined ? response("not found", 404) : response(typeof spec.buildBody === "string" ? spec.buildBody : JSON.stringify(spec.buildBody)); // F36
    if (u === "data/index.json.gz" && spec.progress) return progressResponse(readFileSync(files[u]), spec.progress);
    if (u === "data/calibration.json") return calibrationResponse(spec);
    if (u === "data/method_card.json") return response(spec.methodBody ? JSON.stringify(spec.methodBody) : readFileSync(join(WEB, "data", "method_card.json")));
    if (u === "data/literature.json") return response("not found", 404); // the Literature view is not under test
    if (files[u]) return response(readFileSync(files[u]));
    return response("not found", 404); // includes "health": there is no API server here
  };
  const dom = new JSDOM(html, {
    url: "http://127.0.0.1:8765/index.html" + (spec.hash || ""), runScripts: "dangerously", resources: { interceptors: [intercept] }, pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(window) {
      window.fetch = fakeFetch;
      for (const k of ["DecompressionStream", "Blob", "Response", "TextEncoder", "TextDecoder"]) window[k] = globalThis[k];
      window.scrollTo = () => {};
      // F31: jsdom has no Worker, so the page runs its analysis on the main thread (the fallback). spec.workers, or GENOARCH_DOM_WORKERS=1 in the environment,
      // gives it a Worker that runs web/js/worker.js in a real second thread (tests/js/worker_host.mjs): the page then takes the worker path.
      const wantWorker = spec.workers === undefined ? process.env.GENOARCH_DOM_WORKERS === "1" : spec.workers; // workers: false keeps the page on its own thread
      if (wantWorker) window.Worker = workerFor(wantWorker);
      // the wait before the abstention test starts by itself (milliseconds); progress.js is loaded before DOMContentLoaded, the first ranking comes much later
      if (spec.idleMs !== undefined) window.addEventListener("DOMContentLoaded", () => { if (window.GenoarchProgress) window.GenoarchProgress.config.idleMs = spec.idleMs; });
      if (spec.narrow !== undefined) { // F32: jsdom has no matchMedia; this one answers for a screen below 600 px (or not) and window.__setNarrow(v) changes the answer
        const mq = { matches: !!spec.narrow, media: "", listeners: [], addEventListener(type, fn) { this.listeners.push(fn); }, removeEventListener() {} };
        window.matchMedia = (q) => { mq.media = q; return mq; };
        window.__setNarrow = (v) => { mq.matches = !!v; mq.listeners.forEach((fn) => fn({ matches: mq.matches })); };
      }
      Object.defineProperty(window.navigator, "clipboard", { value: { writeText: async (t) => { clipboard.push(String(t)); } }, configurable: true });
    },
  });
  const { window } = dom, { document } = window;
  const page = { window, document, errors, requests, clipboard, renders: 0 };
  page.q = (sel) => document.querySelector(sel);
  page.qa = (sel) => Array.from(document.querySelectorAll(sel));
  page.waitFor = async (fn, ms = 15000, what = "condition") => {
    const t0 = Date.now();
    for (;;) {
      const v = fn(); if (v) return v;
      if (Date.now() - t0 > ms) throw new Error("timeout waiting for " + what);
      await sleep(15);
    }
  };
  page.click = (el) => { if (el.focus) el.focus(); el.click(); }; // like a keyboard activation: the control has focus, and the click has detail 0
  page.mouseClick = (el) => { el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 })); };
  page.paste = (text) => {
    const input = document.getElementById("term-search");
    const ev = new window.Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(ev, "clipboardData", { value: { getData: () => text } });
    input.dispatchEvent(ev);
    return ev.defaultPrevented; // true when the page handled the paste itself and the text was not typed into the box
  };
  // The analysis is over when the status line no longer says "Analyzing" and the result on the page is not the provisional first step of a two-step analysis (F31).
  page.settled = () => { const s = document.getElementById("status"), r = document.getElementById("results"); return !/^Analyzing/.test(s.textContent) && r.dataset.status !== "pending"; };
  // Run an action that schedules an analysis and wait until its result is on the page (or an error status replaced it).
  page.analysis = async (action) => {
    const before = page.renders;
    action();
    await page.waitFor(() => (page.renders > before || document.getElementById("status").classList.contains("error")) && page.settled(), 20000, "analysis");
    await sleep(5);
  };
  // F20: a download is an anchor with the download attribute that points at a blob: address. jsdom has neither a save step nor createObjectURL, so the
  // address is made here (it names the Blob the page built) and the click is caught before jsdom would try to navigate; nothing is written to disk.
  const blobs = new Map(), downloads = [], revoked = [];
  window.URL.createObjectURL = (blob) => { const u = `blob:http://127.0.0.1:8765/${blobs.size + 1}`; blobs.set(u, blob); return u; };
  window.URL.revokeObjectURL = (u) => { revoked.push(u); };
  document.addEventListener("click", (e) => {
    const a = e.target && e.target.closest ? e.target.closest("a[download]") : null;
    if (!a) return;
    e.preventDefault();
    downloads.push({ name: a.getAttribute("download"), href: a.href, rel: a.getAttribute("rel"), connected: a.isConnected, blob: blobs.get(a.href) || null });
  }, true);
  page.downloads = downloads; page.revoked = revoked;
  // Choose a file in the hidden file field as a user does in the browser's dialog: the field's files list holds it and a change event is sent.
  page.chooseFile = (name, content) => {
    const input = document.getElementById("load-file");
    const file = new window.File([content], name, { type: "application/json" });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    input.dispatchEvent(new window.Event("change", { bubbles: true }));
    return file;
  };
  const summary = document.getElementById("summary");
  if (summary) new window.MutationObserver(() => { page.renders++; }).observe(summary, { childList: true });
  // F05: the page now starts with an empty phenotype list (the examples are buttons). The scenarios that look at a result begin where the page used to open,
  // with the Marfan-like example, which they now choose through its own button. spec.empty keeps the real first-load state, and a link in the address
  // (a "?" after the route) is the list the page opens with, so no example is chosen then.
  page.booted = async () => {
    const status = document.getElementById("status"), results = document.getElementById("results");
    await page.waitFor(() => /HPO/.test(document.getElementById("footer-versions").textContent) || status.classList.contains("error"), 20000, "boot");
    // The first ranking follows the footer. On the main thread it was ready by the time the footer had been seen; a worker answers from another thread (F31).
    await page.waitFor(() => !results.hidden || status.classList.contains("error") || /^Add at least one/.test(status.textContent), 20000, "first ranking");
    if (!results.hidden) await page.waitFor(page.settled, 20000, "first analysis");
    page.firstLoad = { input_status: text(document.getElementById("input-status")), results_hidden: document.getElementById("results").hidden }; // before any example is chosen
    const example = document.querySelector('[data-example="marfan"]');
    if (!spec.empty && example && !status.classList.contains("error") && !/\?/.test(spec.hash || "")) await page.analysis(() => page.click(example));
    await sleep(30);
  };
  // Replace the phenotype list (two or more HPO ids: the paste handler adds them all at once) and wait for the analysis they trigger.
  page.setTerms = async (ids) => {
    await page.analysis(() => { page.click(document.getElementById("clear-terms")); page.paste(ids.join(" ")); });
  };
  // Click "Copy results as JSON" and return what reached the (stubbed) clipboard, parsed.
  page.exportJson = async () => {
    const n = clipboard.length;
    page.click(document.getElementById("copy-json"));
    await page.waitFor(() => clipboard.length > n, 5000, "clipboard write");
    return JSON.parse(clipboard[clipboard.length - 1]);
  };
  page.close = () => window.close();
  return page;
}

const text = (el) => (el ? el.textContent.replace(/\s+/g, " ").trim() : null);

// ------------------------------------------------------------------ scenarios
const SCENARIOS = {};

// F33: boot with a calibration variant and report what a user would see.
SCENARIOS.calibration_boot = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = {};
  const status = d.getElementById("status");
  out.status = text(status); out.status_error = status.classList.contains("error"); out.status_hidden = status.hidden;
  out.data_line = text(d.getElementById("data-line"));
  out.results_hidden = d.getElementById("results").hidden;
  out.summary = text(d.getElementById("summary"));
  out.gene_rows = page.qa("#gene-list tr").length;
  out.announce = text(d.getElementById("result-announce"));
  out.confidence_note = text(d.getElementById("confidence-note"));
  out.confidence_note_links = page.qa("#confidence-note a").map((a) => a.getAttribute("href"));
  out.footer = text(d.getElementById("footer-versions"));
  out.settings_row = page.qa("#summary > div").map((r) => text(r)).pop() || null;
  // A user trying to carry on: the example button must not produce a ranking without calibration.
  const ex = d.querySelector('[data-example="marfan"]');
  if (ex) { page.click(ex); await sleep(450); }
  out.results_hidden_after_example = d.getElementById("results").hidden;
  out.terms_after_example = page.qa("#term-list li").length;
  out.requests = page.requests;
  out.page_errors = page.errors;
  page.close();
  return out;
};

// What a user sees of the result area, as plain data (used by the F01, F02, F03, F24 scenarios).
function snapshot(page) {
  const d = page.document, byId = (id) => d.getElementById(id), t = (id) => text(byId(id));
  const row = (label) => { const r = page.qa("#summary > div").find((x) => text(x.querySelector("dt")) === label); return r ? text(r.querySelector("dd")) : null; };
  const rowEl = (label) => page.qa("#summary > div").find((x) => text(x.querySelector("dt")) === label) || null;
  const btn = byId("show-candidates");
  const controls = btn ? (btn.getAttribute("aria-controls") || "").split(/\s+/).filter(Boolean) : [];
  return {
    results_hidden: byId("results").hidden, result_status: byId("results").dataset.status || null,
    status_line: t("status"), status_error: byId("status").classList.contains("error"),
    refusal_hidden: byId("refusal") ? byId("refusal").hidden : null, refusal_text: t("refusal-text"), refusal_next: t("refusal-next"),
    summary_labels: page.qa("#summary dt").map((x) => text(x)), top_gene_row: row("Top gene"), top_disease_row: row("Top disease"), open_world_row: row("Open-world test"),
    open_world_links: rowEl("Open-world test") ? Array.from(rowEl("Open-world test").querySelectorAll("a")).map((a) => a.getAttribute("href")) : [],
    candidates_hidden: byId("candidates") ? byId("candidates").hidden : null, evidence_hidden: byId("evidence-section") ? byId("evidence-section").hidden : null,
    button: btn ? { text: text(btn), expanded: btn.getAttribute("aria-expanded"), controls, controls_exist: controls.every((id) => !!byId(id)), type: btn.getAttribute("type") } : null,
    gene_rows: page.qa("#gene-list tr").length, disease_rows: page.qa("#disease-list tr").length, next_rows: page.qa("#next-list tr").length, hyp_rows: page.qa("#hyp-list tr").length,
    announce: t("result-announce"), confidence_note: t("confidence-note"),
  };
}

// Boot, optionally replace the terms, and report the result area.
SCENARIOS.analyze_terms = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  if (spec.terms) await page.setTerms(spec.terms);
  const out = snapshot(page);
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F01: abstained -> fold -> unfold -> re-run -> answered -> abstained again, with the export taken in the last state.
SCENARIOS.refusal_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const out = { steps: {} };
  await page.setTerms(spec.abstain_terms);
  out.steps.abstained = snapshot(page);
  page.click(page.q("#show-candidates")); await sleep(30);
  out.steps.expanded = snapshot(page);
  await page.analysis(() => { const sel = page.q("#null-select"); sel.value = spec.rerun_null || "200"; sel.dispatchEvent(new page.window.Event("change", { bubbles: true })); });
  out.steps.rerun_expanded = snapshot(page);
  await page.setTerms(spec.answer_terms);
  out.steps.answered = snapshot(page);
  await page.setTerms(spec.abstain_terms);
  out.steps.abstained_again = snapshot(page);
  out.export = await page.exportJson();
  out.page_errors = page.errors;
  page.close();
  return out;
};

// The status field must reach the page and the export even when a server result lacks it (the API response model drops unknown fields).
SCENARIOS.status_without_field = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const proto = page.window.GenoarchEngine.Engine.prototype, original = proto.analyze;
  proto.analyze = function (...args) { const r = original.apply(this, args); delete r.status; return r; };
  await page.setTerms(spec.terms);
  const out = { snapshot: snapshot(page), export: await page.exportJson(), page_errors: page.errors };
  page.close();
  return out;
};

// F03: render results whose open-world block is replaced (one boot, one entry of spec.patches after another), to check the p-value display at
// p values the small fixture cannot produce.
SCENARIOS.open_world_patched = async (spec) => {
  const page = await bootPage({ ...spec, workers: false }); // the patch below is made in this page: it has an effect only when the analysis runs on the page's own thread
  await page.booted();
  const proto = page.window.GenoarchEngine.Engine.prototype, original = proto.analyze;
  const out = { rows: [] };
  for (const patch of spec.patches) {
    proto.analyze = function (...args) {
      const r = original.apply(this, args);
      if (r.uncertainty) { Object.assign(r.uncertainty.open_world, patch); r.status = patch.abstain ? "abstained" : "answered"; }
      return r;
    };
    await page.setTerms(spec.terms);
    out.rows.push(snapshot(page));
  }
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F03: the Absent control. Set the present terms, add two more terms and mark them Absent: the present set is back to what it was, so at the
// fitted absent weight the open-world block must be identical. Then raise the absent weight and look at the note again.
SCENARIOS.absent_toggle = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  const view = async () => ({ note: text(byId("absent-note")), note_hidden: byId("absent-note").hidden,
    described_by: page.qa('#term-list [data-k][data-status="absent"]').map((b) => b.getAttribute("aria-describedby")),
    next_described_by: page.qa('#next-list button[data-status="absent"]').map((b) => b.getAttribute("aria-describedby")),
    export: await page.exportJson(), open_world_row: text(page.qa("#summary > div").find((r) => text(r.querySelector("dt")) === "Open-world test").querySelector("dd")) });
  await page.setTerms(spec.present);
  out.before = await view();
  await page.analysis(() => page.paste(spec.extra.join(" ")));
  for (const id of spec.extra) {
    const li = page.qa("#term-list li").find((x) => x.textContent.includes(id));
    await page.analysis(() => page.click(li.querySelector('[data-k][data-status="absent"]')));
  }
  out.after = await view();
  const beta = byId("beta-input");
  await page.analysis(() => { beta.value = "0.5"; beta.dispatchEvent(new page.window.Event("input", { bubbles: true })); });
  out.with_beta = await view();
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F17 and F18: what the Legal page prints and what the export carries about the data.
SCENARIOS.data_notice = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  await page.setTerms(spec.terms);
  const doc = page.document, byId = (id) => doc.getElementById(id), out = { export: await page.exportJson() };
  out.legal = { derived: text(byId("legal-derived")), statement: text(byId("legal-hpo-statement")), citation: text(byId("legal-hpo-citation")) };
  out.footer = text(byId("footer-versions"));
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F23: the skip link on the four views other than Analyze, and the router's handling of a hash that names an element on the page.
SCENARIOS.skip_link = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, w = page.window, out = {};
  const views = () => page.qa(".view").filter((v) => !v.hidden).map((v) => v.dataset.view);
  for (const view of ["method", "literature", "about", "legal"]) {
    w.location.hash = "#" + view;
    await page.waitFor(() => views()[0] === view, 5000, "view " + view);
    await sleep(40);
    const rec = { title_before: d.title };
    const skip = page.q(".skip");
    skip.focus();
    page.click(skip); // keyboard activation of the link
    await sleep(60);
    rec.after_click = { hash: w.location.hash, views: views(), title: d.title, active_id: d.activeElement ? d.activeElement.id : null };
    w.location.hash = "#main"; // what the link used to do: a hash that is the id of an element, not a route
    await sleep(80);
    rec.after_hash = { hash: w.location.hash, views: views(), title: d.title };
    w.location.hash = "#" + view;
    await sleep(60);
    out[view] = rec;
  }
  w.location.hash = "#nonsense";
  await sleep(80);
  out.unknown = { views: views(), title: d.title };
  out.page_errors = page.errors;
  page.close();
  // A page opened at an address that ends in #main (an old bookmark of the skip link) has no view yet: it opens the analysis view.
  const at = await bootPage(Object.assign({}, spec, { hash: "#main" }));
  await at.booted();
  out.opened_at_main = { views: at.qa(".view").filter((v) => !v.hidden).map((v) => v.dataset.view), title: at.document.title, errors: at.errors };
  at.close();
  return out;
};

// What the phenotype list shows, as plain data: name, id and which of the two status buttons is pressed.
function termRows(page) {
  return page.qa("#term-list li").map((li) => {
    const pressed = Array.from(li.querySelectorAll("input[type='radio']:checked")).map((b) => b.dataset.status)[0] || null;
    return { name: text(li.querySelector(".t-name")), id: text(li.querySelector(".t-id")), status: pressed, text: text(li) };
  });
}

// The rows of the summary under Results as { label: text }.
function summaryRows(page) {
  return Object.fromEntries(page.qa("#summary > div").map((r) => [text(r.querySelector("dt")), text(r.querySelector("dd"))]));
}

// F10, F11: paste text into the search box one step at a time and report what the user sees after each paste: the status line under the box,
// the phenotype list, the search box content, whether the page took over the paste, and how many analyses ran. Each step is
// { name, text, clear?, analysis? }: clear empties the list first; analysis says the paste should end in a new ranking.
SCENARIOS.paste_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = { steps: [] }, box = d.getElementById("term-search"), line = d.getElementById("input-status");
  out.status_line = { present: !!line, role: line && line.getAttribute("role"), live: line && line.getAttribute("aria-live"), text: page.firstLoad.input_status }; // the line at first load: nothing is announced before the user acts
  for (const step of spec.steps) {
    if (step.clear) { page.click(d.getElementById("clear-terms")); await sleep(300); }
    const before = page.renders;
    const prevented = page.paste(step.text);
    if (step.analysis) await page.waitFor(() => page.renders > before && page.settled(), 20000, "analysis after " + step.name);
    else await sleep(step.wait || 320);
    out.steps.push({ name: step.name, prevented, status_line: text(line), terms: termRows(page), search_value: box.value, renders: page.renders - before,
      result_hidden: d.getElementById("results").hidden, status: text(d.getElementById("status")), summary: summaryRows(page) });
  }
  if (spec.export) out.export = await page.exportJson();
  out.requests = page.requests; out.page_errors = page.errors;
  page.close();
  return out;
};

// F08, F12: type into the search box and press keys, one step at a time, and report what the user sees: the line under the box, the suggestions, the
// highlighted option, the phenotype list and the box content. A step is { name, type?, key?, blur?, clear?, wait? }.
SCENARIOS.typed_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, box = d.getElementById("term-search"), line = d.getElementById("input-status"), out = { steps: [] };
  out.attrs = { describedby: box.getAttribute("aria-describedby"), help: text(d.getElementById(box.getAttribute("aria-describedby") || "none")), role: box.getAttribute("role"),
    expanded: box.getAttribute("aria-expanded"), status_role: line.getAttribute("role") };
  const press = (k) => { const ev = new page.window.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }); box.dispatchEvent(ev); return ev.defaultPrevented; };
  // The search runs after a pause in typing and its sentence after another pause; on the real index the first search also builds its tables. Wait until
  // the line, the suggestions and the phenotype list have not changed for a while (at least `quiet` ms after the action, at most 10 s).
  const view = () => [text(line), d.getElementById("term-results").innerHTML.length, d.getElementById("term-list").innerHTML.length, box.value].join("|");
  const settle = async (quiet) => {
    const t0 = Date.now(); let last = view(), changed = t0;
    for (;;) {
      await sleep(40);
      const now = Date.now(), cur = view();
      if (cur !== last) { last = cur; changed = now; }
      if (now - changed >= quiet && now - t0 >= quiet) return;
      if (now - t0 > 10000) return;
    }
  };
  for (const step of spec.steps) {
    let prevented = null;
    if (step.clear) { page.click(d.getElementById("clear-terms")); await sleep(300); box.value = ""; }
    if (step.type !== undefined) { box.focus(); box.value = step.type; box.dispatchEvent(new page.window.Event("input", { bubbles: true })); await settle(step.wait || 600); }
    if (step.key) { prevented = press(step.key); await settle(step.wait || 400); }
    if (step.blur) { box.blur(); await settle(step.wait || 300); }
    const options = page.qa("#term-results li");
    const act = box.getAttribute("aria-activedescendant");
    out.steps.push({ name: step.name, prevented, status_line: text(line), options: options.map((li) => text(li)), list_hidden: d.getElementById("term-results").hidden,
      active_id: act, active_text: act ? text(d.getElementById(act)) : null, selected: options.filter((li) => li.getAttribute("aria-selected") === "true").length,
      expanded: box.getAttribute("aria-expanded"), terms: termRows(page), value: box.value, focus: d.activeElement === box });
  }
  out.requests = page.requests; out.page_errors = page.errors;
  page.close();
  return out;
};

// F14: the Settings controls. Each step is { name, set?: { selector, value }, click?: selector, paste?: text, clear?: true } and the page is
// reported after it: the phenotype rows, the notes under the share and absent-weight inputs, the summary rows and the status line.
SCENARIOS.settings_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = { steps: [] }, val = (id) => d.getElementById(id).value;
  const report = (name) => ({ name, terms: termRows(page), broad_value: val("broad-input"), broad_note: text(d.getElementById("broad-note")), beta_value: val("beta-input"),
    beta_note: text(d.getElementById("beta-note")), summary: summaryRows(page), status: text(d.getElementById("status")), input_status: text(d.getElementById("input-status")),
    results_hidden: d.getElementById("results").hidden });
  out.start = report("start");
  out.attrs = { broad: { min: d.getElementById("broad-input").min, max: d.getElementById("broad-input").max, describedby: d.getElementById("broad-input").getAttribute("aria-describedby"),
    label: text(d.querySelector('label[for="broad-input"]')) }, beta_note_role: d.getElementById("beta-note").getAttribute("role") };
  for (const step of spec.steps) {
    if (step.clear) { page.click(d.getElementById("clear-terms")); await sleep(300); }
    if (step.paste) await page.analysis(() => page.paste(step.paste));
    if (step.set) {
      const el = d.querySelector(step.set.selector);
      await page.analysis(() => { el.value = step.set.value; el.dispatchEvent(new page.window.Event("input", { bubbles: true })); });
    }
    if (step.click) await page.analysis(() => page.click(d.querySelector(step.click)));
    out.steps.push(report(step.name));
  }
  if (spec.export) out.export = await page.exportJson();
  out.page_errors = page.errors;
  page.close();
  return out;
};

// What has keyboard focus, as plain data.
function active(page) {
  const a = page.document.activeElement;
  if (!a || a === page.document.body) return { tag: "BODY", id: null, label: null, text: null };
  const data = (k) => (a.dataset[k] === undefined ? null : a.dataset[k]);
  return { tag: a.tagName, id: a.id || null, label: a.getAttribute("aria-label"), text: text(a), exclude: data("exclude"), add: data("add"), status: data("status"), unexclude: data("unexclude") };
}

// F24: keyboard activation of Rule out, Present, Absent and Restore, and one mouse activation. Focus and the live region after each re-render.
SCENARIOS.focus_after_actions = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = {};
  const announce = () => text(d.getElementById("result-announce"));
  const diseases = () => page.qa("#disease-list .row-pick").map((b) => text(b));
  const nextName = (row, status) => { const b = page.q(`#next-list tr:nth-child(${row}) [data-add][data-status="${status}"]`); return b ? (b.getAttribute("aria-label") || "").replace(/^Mark | (present|absent)$/g, "") : null; };
  out.heading = { tag: d.getElementById("results-title") ? d.getElementById("results-title").tagName : null, tabindex: d.getElementById("results-title") ? d.getElementById("results-title").getAttribute("tabindex") : null, text: text(d.getElementById("results-title")) };
  out.initial = { diseases: diseases(), next_rows: page.qa("#next-list tr").length };

  let before = diseases();
  await page.analysis(() => page.click(page.q('#disease-list [data-exclude="0"]')));
  out.rule_out = { ruled: before[0], diseases: diseases(), active: active(page), announce: announce() };

  const presentName = nextName(1, "present");
  await page.analysis(() => page.click(page.q('#next-list tr:nth-child(1) [data-add][data-status="present"]')));
  out.present = { term: presentName, active: active(page), announce: announce(), terms: page.qa("#term-list .t-name").map((x) => text(x)) };

  const absentName = nextName(2, "absent");
  await page.analysis(() => page.click(page.q('#next-list tr:nth-child(2) [data-add][data-status="absent"]')));
  out.absent = { term: absentName, active: active(page), announce: announce(), absent_terms: page.qa("#term-list li.is-absent .t-name").map((x) => text(x)) };

  before = diseases();
  const last = before.length - 1;
  await page.analysis(() => page.click(page.q(`#disease-list [data-exclude="${last}"]`)));
  out.rule_out_last = { ruled: before[last], diseases: diseases(), active: active(page), announce: announce() };

  const ruledOut = page.qa("#excluded-list li span").map((x) => text(x));
  out.excluded = ruledOut;
  await page.analysis(() => page.click(page.q('#excluded-list [data-unexclude="0"]')));
  out.restore_first = { restored: ruledOut[0], active: active(page), announce: announce(), left: page.qa("#excluded-list li").length };
  await page.analysis(() => page.click(page.q('#excluded-list [data-unexclude="0"]')));
  out.restore_last = { restored: ruledOut[1], active: active(page), announce: announce(), left: page.qa("#excluded-list li").length, box_hidden: d.getElementById("excluded-box").hidden };

  before = diseases();
  const clicked = page.q('#disease-list [data-exclude="0"]');
  clicked.focus(); // a mouse press focuses the button in the browsers that matter; the re-render then removes it
  await page.analysis(() => page.mouseClick(clicked));
  out.mouse = { ruled: before[0], active: active(page), announce: announce() };

  out.page_errors = page.errors;
  page.close();
  return out;
};

// F24 with F01: ruling out a disease can make the open-world test abstain, which folds the tables behind "Show candidates anyway". The next
// row's button is then hidden and cannot take focus, so focus goes to the results heading. With the tables shown it goes to the next row.
SCENARIOS.focus_when_folded = async (spec) => {
  const page = await bootPage({ ...spec, workers: false }); // the patch below is made in this page: it has an effect only when the analysis runs on the page's own thread
  await page.booted();
  const d = page.document, out = {};
  const proto = page.window.GenoarchEngine.Engine.prototype, original = proto.analyze;
  proto.analyze = function (present, absent, opts) { // abstain whenever a disease is ruled out
    const r = original.call(this, present, absent, opts);
    if (r.uncertainty && opts && opts.exclude_diseases && opts.exclude_diseases.length) {
      Object.assign(r.uncertainty.open_world, { abstain: true, p_value: 1 }); r.status = "abstained";
    }
    return r;
  };
  const announce = () => text(d.getElementById("result-announce"));
  out.start = { status: d.getElementById("results").dataset.status, candidates_hidden: d.getElementById("candidates").hidden };
  const first = text(page.q("#disease-list .row-pick"));
  await page.analysis(() => page.click(page.q('#disease-list [data-exclude="0"]')));
  out.folded = { ruled: first, status: d.getElementById("results").dataset.status, candidates_hidden: d.getElementById("candidates").hidden, active: active(page), announce: announce() };
  page.click(page.q("#show-candidates")); // folds and unfolds without a new analysis
  await sleep(30);
  out.shown = { candidates_hidden: d.getElementById("candidates").hidden, expanded: page.q("#show-candidates").getAttribute("aria-expanded") };
  const second = text(page.q("#disease-list .row-pick"));
  await page.analysis(() => page.click(page.q('#disease-list [data-exclude="0"]')));
  out.shown_then_rule_out = { ruled: second, status: d.getElementById("results").dataset.status, candidates_hidden: d.getElementById("candidates").hidden, active: active(page), announce: announce() };
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F13: the opt-in permalink. Boot (spec.hash may hold a link), then run steps { name, click?, hash?, analysis?, wait? } and report the page after each:
// the phenotype rows, the line under the box, the address, the link box and its field, the clipboard and the requests the page made.
SCENARIOS.permalink_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, w = page.window, byId = (id) => d.getElementById(id), line = byId("input-status"), field = byId("permalink-url"), out = { steps: [] };
  const report = (name) => ({ name, terms: termRows(page), input_status: text(line), hash: w.location.hash, href: w.location.href, box_hidden: byId("permalink-box").hidden,
    url: field.value, focus: d.activeElement ? d.activeElement.id : null,
    selected: field.value.length > 0 && field.selectionStart === 0 && field.selectionEnd === field.value.length, results_hidden: byId("results").hidden,
    status: text(byId("status")), summary: summaryRows(page), views: page.qa(".view").filter((v) => !v.hidden).map((v) => v.dataset.view),
    nav_current: page.qa(".nav a[aria-current]").map((a) => a.dataset.route), clipboard: page.clipboard.slice() });
  out.boot = report("boot");
  const btn = byId("make-link"), copy = byId("copy-link");
  out.attrs = { make: { tag: btn.tagName, type: btn.getAttribute("type"), describedby: btn.getAttribute("aria-describedby"), tabindex: btn.getAttribute("tabindex") },
    copy: { tag: copy.tagName, type: copy.getAttribute("type"), tabindex: copy.getAttribute("tabindex") },
    field: { tag: field.tagName, readonly: field.readOnly, label: text(d.querySelector('label[for="permalink-url"]')), tabindex: field.getAttribute("tabindex") },
    note: text(byId("link-note")), note_in_dom_order_after_button: !!(btn.compareDocumentPosition(byId("link-note")) & 4),
    status_role: line.getAttribute("role"), status_live: line.getAttribute("aria-live"),
    hpo_links: page.qa("#term-list a, #next-list a").map((a) => ({ href: a.getAttribute("href"), target: a.getAttribute("target"), rel: a.getAttribute("rel") })) };
  for (const step of spec.steps || []) {
    if (step.hash !== undefined) {
      if (step.analysis) await page.analysis(() => { w.location.hash = step.hash; });
      else { w.location.hash = step.hash; await sleep(step.wait || 250); }
    }
    if (step.click) { page.click(d.querySelector(step.click)); await sleep(step.wait || 120); }
    if (step.add) { await page.analysis(() => page.paste(step.add)); }
    out.steps.push(report(step.name));
  }
  out.requests = page.requests; out.page_errors = page.errors;
  page.close();
  return out;
};

// F15: the provenance block of a result, on the page and in the export, for a result computed in the browser and (spec.health set) for one a stand-in
// server computed. spec.health is the server's health reply and spec.serverEngine the engine string its results carry.
SCENARIOS.provenance_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  const view = async () => ({ export: await page.exportJson(), rows: Object.fromEntries(page.qa("#prov-list > div").map((r) => [text(r.querySelector("dt")), text(r.querySelector("dd"))])),
    ruo: text(byId("prov-ruo")), heading: text(byId("prov-title")), section_in_results: !!byId("results").querySelector("#provenance") });
  out.browser = await view();
  if (spec.health) {
    await page.waitFor(() => !byId("engine-switch").hidden, 5000, "the engine switch");
    const sel = byId("engine-select");
    await page.analysis(() => { sel.value = "server"; sel.dispatchEvent(new page.window.Event("change", { bubbles: true })); });
    out.server = await view();
  }
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F20: Download JSON and Download CSV (and Copy results as JSON for comparison): what each file holds, how it was made and what the page said. spec.terms
// replaces the list first; spec.buttons names the buttons to press, in order.
SCENARIOS.export_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  if (spec.terms) await page.setTerms(spec.terms);
  const d = page.document, byId = (id) => d.getElementById(id), out = { downloads: [] };
  const control = (id) => { const el = byId(id); return el ? { tag: el.tagName, type: el.getAttribute("type"), tabindex: el.getAttribute("tabindex"), disabled: el.disabled === true, hidden: el.hidden,
    label: text(el), describedby: el.getAttribute("aria-describedby"), described_exists: el.getAttribute("aria-describedby") ? !!byId(el.getAttribute("aria-describedby")) : null,
    described_text: el.getAttribute("aria-describedby") ? text(byId(el.getAttribute("aria-describedby"))) : null,
    inside_results: !!el.closest("#results") } : null; };
  out.controls = Object.fromEntries(["download-json", "download-csv", "copy-json", "load-saved"].map((id) => [id, control(id)]));
  const file = byId("load-file");
  out.file_input = { tag: file.tagName, type: file.getAttribute("type"), accept: file.getAttribute("accept"), hidden: file.hidden, label: file.getAttribute("aria-label") };
  out.note_role = { copy_note: [byId("copy-note").getAttribute("role"), text(byId("copy-note"))], export_note: text(byId("export-note")), load_note: text(byId("load-note")) };
  const after = page.requests.length;
  for (const id of spec.buttons || ["download-json", "download-csv"]) {
    const n = page.downloads.length;
    page.click(byId(id));
    await page.waitFor(() => page.downloads.length > n, 5000, "download after " + id);
    const dl = page.downloads[page.downloads.length - 1];
    out.downloads.push({ button: id, name: dl.name, rel: dl.rel, connected: dl.connected, href_scheme: dl.href.split(":")[0], type: dl.blob.type, size: dl.blob.size,
      text: await dl.blob.text(), note: text(byId("copy-note")) });
  }
  out.copy_text = null;
  if (spec.copy !== false) { out.copy = await page.exportJson(); out.copy_text = page.clipboard[page.clipboard.length - 1]; }
  out.requests_since = page.requests.slice(after);
  out.revoked = page.revoked.length;
  out.anchors_left = page.qa("a[download]").length;
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F20: Load saved results. Boot, then run steps in order. A step may do any of: set_terms (replace the list), absent (term row numbers to mark Absent), settings
// ({ universe, mode, beta, null_samples }), rule_out (row number of the disease table), save (press Download JSON and keep the file), reset (Clear all and
// Restore fitted settings), file ({ name, text } or { saved: true } for the file kept by save). After each step the page is reported as data.
SCENARIOS.load_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, w = page.window, byId = (id) => d.getElementById(id), line = byId("input-status"), out = { steps: [] };
  const change = (el, type) => el.dispatchEvent(new w.Event(type || "change", { bubbles: true }));
  const view = (name) => ({ name, input_status: text(line), terms: termRows(page), excluded: page.qa("#excluded-list li").map((li) => text(li.querySelector("span"))),
    controls: { universe: (d.querySelector('input[name="universe"]:checked') || {}).value || null, mode: byId("mode-select").value, beta: byId("beta-input").value, null_samples: byId("null-select").value },
    results_hidden: byId("results").hidden, status: text(byId("status")), summary: summaryRows(page), top_diseases: page.qa("#disease-list tr .row-pick").map((b) => text(b)),
    beta_note: text(byId("beta-note")), focus: d.activeElement ? d.activeElement.id : null, requests: page.requests.length });
  let saved = null;
  out.saves = [];
  out.boot = view("boot");
  for (const step of spec.steps || []) {
    if (step.set_terms) await page.setTerms(step.set_terms);
    for (const k of step.absent || []) await page.analysis(() => page.click(page.q(`#term-list [data-k="${k}"][data-status="absent"]`)));
    if (step.settings) {
      const s = step.settings;
      await page.analysis(() => {
        if (s.universe) { const r = d.querySelector(`input[name="universe"][value="${s.universe}"]`); r.checked = true; change(r); }
        if (s.mode) { byId("mode-select").value = s.mode; change(byId("mode-select")); }
        if (s.beta !== undefined) { byId("beta-input").value = String(s.beta); change(byId("beta-input"), "input"); }
        if (s.null_samples !== undefined) { byId("null-select").value = String(s.null_samples); change(byId("null-select")); }
      });
    }
    if (step.rule_out !== undefined) await page.analysis(() => page.click(page.q(`#disease-list [data-exclude="${step.rule_out}"]`)));
    if (step.save) {
      const n = page.downloads.length;
      page.click(byId("download-json"));
      await page.waitFor(() => page.downloads.length > n, 5000, "download");
      saved = await page.downloads[page.downloads.length - 1].blob.text();
      out.saves.push({ name: page.downloads[page.downloads.length - 1].name, text: saved });
    }
    if (step.reset) { page.click(byId("clear-terms")); page.click(byId("reset-settings")); await sleep(350); }
    if (step.file) {
      line.textContent = "";
      const input = byId("load-file"); let opened = 0; input.addEventListener("click", () => { opened++; });
      page.click(byId("load-saved")); // the button opens the file field
      out.opened_by_button = (out.opened_by_button || 0) + opened;
      page.chooseFile(step.file.name || "saved-results.json", step.file.saved ? saved : step.file.text);
      await page.waitFor(() => text(line) !== "" && page.settled(), 20000, "the message after choosing a file");
      await sleep(30);
    }
    out.steps.push(view(step.name || "step"));
  }
  out.requests = page.requests; out.page_errors = page.errors;
  page.close();
  return out;
};

// F20: the print stylesheet cannot be applied under jsdom (no print media). The test reads the @media print block and passes the selectors it hides
// (spec.hidden); this reports, on the page with a result on it, which elements of spec.must_print sit inside a hidden selector and whether every element
// of spec.must_hide is covered by one.
SCENARIOS.print_css = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const out = { must_print: {}, must_hide: {} };
  const covered = (el) => spec.hidden.filter((h) => { try { return el.matches(h) || !!el.closest(h); } catch (e) { return false; } });
  for (const sel of spec.must_print) { const els = page.qa(sel); out.must_print[sel] = { count: els.length, hidden_by: Array.from(new Set(els.flatMap(covered))) }; }
  for (const sel of spec.must_hide) { const els = page.qa(sel); out.must_hide[sel] = { count: els.length, uncovered: els.filter((el) => covered(el).length === 0).length }; }
  out.bad_selectors = spec.hidden.filter((h) => { try { page.document.querySelector(h); return false; } catch (e) { return true; } });
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F05: the first-use state and the marks on the Diseases table. The page is booted in its real first-load state (spec.empty is set here). The report holds what a
// visitor sees before doing anything, after choosing an example set, after one more change of the list, and after Clear all phenotypes.
function diseaseMarks(page) {
  const d = page.document, byId = (id) => d.getElementById(id);
  const rowFor = (label) => { const r = page.qa("#summary > div").find((x) => text(x.querySelector("dt")) === label); return r ? text(r.querySelector("dd")) : null; };
  return {
    rows: page.qa("#disease-list tr").map((tr) => ({ rank: text(tr.querySelector(".rk")), id: text(tr.querySelector(".id")), name: text(tr.querySelector(".row-pick")), genes: text(tr.querySelector("td.mono-list")),
      classes: tr.className.split(/\s+/).filter(Boolean), flags: Array.from(tr.querySelectorAll(".flag")).map((f) => ({ text: text(f), classes: f.className.split(/\s+/).filter(Boolean) })),
      line: tr.querySelector(".flag-line") ? text(tr.querySelector(".flag-line")) : null })),
    legend: byId("disease-flags-note") ? text(byId("disease-flags-note")) : null, legend_hidden: byId("disease-flags-note") ? byId("disease-flags-note").hidden : null,
    no_gene_row: rowFor("Without a linked gene"), summary_labels: page.qa("#summary dt").map((x) => text(x)),
  };
}
SCENARIOS.first_use_flow = async (spec) => {
  spec = Object.assign({ empty: true }, spec);
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  const view = () => ({ terms: page.qa("#term-list .t-name").map((x) => text(x)), results_hidden: byId("results").hidden, status: text(byId("status")), input_status: text(byId("input-status")),
    example_note: text(byId("example-note")), example_note_hidden: byId("example-note").hidden, renders: page.renders, summary_text: text(byId("summary")) });
  out.boot = view();
  out.buttons = page.qa("#example-buttons [data-example]").map((b) => ({ key: b.dataset.example, label: text(b), tag: b.tagName, type: b.getAttribute("type") }));
  out.requests_at_boot = page.requests.slice();
  const marfan = d.querySelector('[data-example="marfan"]');
  await page.analysis(() => page.click(marfan));
  out.example = Object.assign(view(), diseaseMarks(page));
  out.example_status_region = { role: byId("input-status").getAttribute("role"), live: byId("input-status").getAttribute("aria-live"), note_live: byId("example-note").getAttribute("aria-live"), note_role: byId("example-note").getAttribute("role") };
  // one more change of the list: the example is no longer the list, so the note goes
  await page.analysis(() => page.click(page.q('#term-list [data-remove="0"]')));
  await sleep(20);
  out.after_remove = view();
  // the example again, then Clear all phenotypes
  await page.analysis(() => page.click(marfan));
  out.example_again = view();
  page.click(byId("clear-terms"));
  await sleep(450);
  out.after_clear = view();
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F04: the "How to read this" panel, the labels of the gene value and the Method page additions. The example set is chosen first (see page.booted), so a result is on the page.
SCENARIOS.how_to_read_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  const row = (label) => { const r = page.qa("#summary > div").find((x) => text(x.querySelector("dt")) === label); return r ? text(r.querySelector("dd")) : null; };
  out.items = page.qa("#howto-list li").map((li) => text(li));
  out.heading = text(byId("howto-title")); out.in_results = byId("results").contains(byId("howto")); out.links = page.qa("#howto-list a").map((a) => a.getAttribute("href"));
  out.labelledby = byId("howto").getAttribute("aria-labelledby");
  out.settings_row = row("Settings"); out.top_gene_row = row("Top gene"); out.no_gene_row = row("Without a linked gene"); out.announce = text(byId("result-announce"));
  out.genes_note = text(byId("genes-note")); out.genes_table_describedby = page.q("table.genes").getAttribute("aria-describedby");
  page.window.location.hash = "#method";
  await page.waitFor(() => byId("method-body").dataset.done, 10000, "method page");
  const metrics = page.qa("#method-body table.metrics").find((t) => text(t.querySelector("th")) === "Metric");
  out.metric_rows = metrics ? Array.from(metrics.querySelectorAll("tbody tr")).map((tr) => Array.from(tr.cells).map((c) => text(c))) : null;
  out.gene_reliability_note = text(byId("gene-reliability-note"));
  out.note_follows_figure = !!(byId("gene-reliability-note") && byId("gene-reliability-note").previousElementSibling && byId("gene-reliability-note").previousElementSibling.matches("figure.reliability"));
  out.figures = page.qa("#method-body figure.reliability svg").map((v) => v.getAttribute("aria-label"));
  out.all_config_note = text(byId("all-config-note")); out.all_config_links = page.qa("#all-config-note a").map((a) => a.getAttribute("href"));
  out.note_follows_all_config_table = !!(byId("all-config-note") && byId("all-config-note").previousElementSibling && byId("all-config-note").previousElementSibling.querySelector("table.metrics"));
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F22: does the page look for the API? Reports the requests the page made and whether the engine switch is shown. spec.health stands in for a host that serves the API,
// and the opt-in tag is put into the page for it unless spec.noServerTag is set.
SCENARIOS.server_detect_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  await sleep(400); // detectServer runs after the first analysis
  const d = page.document, out = {};
  out.requests = page.requests.slice();
  out.switch_hidden = d.getElementById("engine-switch").hidden;
  out.tag = d.querySelector('meta[name="genoarch-server"]') ? d.querySelector('meta[name="genoarch-server"]').getAttribute("content") : null;
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F06: the empty state, the Getting started panel, the worked example and the Cite this box, at first load, with a result, and after Clear all phenotypes.
SCENARIOS.getting_started_flow = async (spec) => {
  spec = Object.assign({ empty: true }, spec);
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  const view = () => ({ status: text(byId("status")), status_hidden: byId("status").hidden, panel_hidden: byId("getting-started").hidden, results_hidden: byId("results").hidden,
    steps: page.qa("#getting-started .gs-steps li").map((x) => text(x)), example: text(byId("gs-example")),
    example_button: page.qa("#gs-example [data-example]").map((b) => ({ key: b.dataset.example, tag: b.tagName, type: b.getAttribute("type"), text: text(b) })),
    empty_messages: page.qa("body *").filter((e) => e.children.length === 0 && /Add at least one present phenotype/.test(e.textContent) && !e.closest("[hidden]")).map((e) => e.id || e.tagName) });
  out.boot = view();
  out.term_empty_exists = !!byId("term-empty");
  out.cite = { heading: text(byId("cite-title")), items: page.qa("#cite-list li").map((x) => text(x)), section_id: byId("cite-this").id, inside_analyze: !!byId("cite-this").closest('[data-view="analyze"]') };
  const w = page.window;
  await page.analysis(() => page.click(d.querySelector("#gs-example [data-example]")));
  out.after_example = view();
  page.click(byId("clear-terms"));
  await sleep(450);
  out.after_clear = view();
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F16: "Knowledge as of" in the result header, the JSON export, the CSV export and the sentence on the Method page.
SCENARIOS.knowledge_flow = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, byId = (id) => d.getElementById(id), out = {};
  out.line = text(byId("knowledge-line"));
  out.line_follows_heading = byId("knowledge-line").previousElementSibling === byId("results-title");
  out.export = await page.exportJson();
  page.click(byId("download-csv"));
  await page.waitFor(() => page.downloads.length > 0 && page.downloads[page.downloads.length - 1].blob, 5000, "csv download");
  out.csv = await page.downloads[page.downloads.length - 1].blob.text();
  page.window.location.hash = "#method";
  await page.waitFor(() => byId("method-body").dataset.done, 10000, "method page");
  out.release_note = text(byId("release-note"));
  out.references = { items: page.qa("#references li").map((x) => text(x)), links: page.qa("#references a").map((a) => a.getAttribute("href")), note: text(page.q("#references .note")),
    heading: text(byId("references-title")), next_heading: text(byId("references").nextElementSibling), previous_heading: text(byId("references").previousElementSibling) };
  out.release_note_after_data_heading = !!(byId("release-note") && byId("release-note").previousElementSibling && byId("release-note").previousElementSibling.previousElementSibling && text(byId("release-note").previousElementSibling.previousElementSibling) === "Data");
  out.page_errors = page.errors;
  page.close();
  return out;
};

// F24: focus moves only if it was lost. A user who tabs to another control before the ranking is redrawn keeps that control.
SCENARIOS.focus_not_stolen = async (spec) => {
  const page = await bootPage(spec);
  await page.booted();
  const d = page.document, out = {};
  const search = d.getElementById("term-search");
  const ruled = text(page.q("#disease-list .row-pick"));
  await page.analysis(() => { page.click(page.q('#disease-list [data-exclude="0"]')); search.focus(); }); // the user moves on before the redraw
  out.moved_on = { ruled, active: active(page), announce: text(d.getElementById("result-announce")) };
  out.page_errors = page.errors;
  page.close();
  return out;
};

// Scenarios that live in files of their own: each exports register(SCENARIOS, tools) with the page tools of this file.
const SCENARIO_MODULES = ["dom_worker_scenarios.mjs"];

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  for (const file of SCENARIO_MODULES) (await import("./" + file)).register(SCENARIOS, { bootPage, text, snapshot, sleep, active });
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  const out = await SCENARIOS[name](spec);
  // jsdom keeps timers alive, so the process ends here; it waits for the write to finish first, because a pipe takes only 64 KB at once and the
  // reports of the export scenarios are larger than that.
  process.stdout.write(JSON.stringify(out), () => process.exit(0));
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
