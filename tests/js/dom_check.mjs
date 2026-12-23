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

async function bootPage(spec) {
  const { JSDOM, VirtualConsole, requestInterceptor } = jsdomModule();
  const html = readFileSync(join(WEB, "index.html"), "utf8");
  const errors = [], requests = [], clipboard = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  vc.on("error", (...a) => errors.push(a.map(String).join(" ")));
  // Sub-resource loading of the page itself (its three scripts and the stylesheet) is answered from web/ and nothing else is reachable:
  // every other request is answered with an empty 404 by this interceptor, so no socket is ever opened.
  const intercept = requestInterceptor((request) => {
    const m = new URL(request.url).pathname.match(/\/(js\/[a-z]+\.js|css\/app\.css)$/);
    if (m) {
      const type = m[1].endsWith(".js") ? "application/javascript" : "text/css";
      return new Response(readFileSync(join(WEB, m[1])), { status: 200, headers: { "Content-Type": type } });
    }
    return new Response("not found", { status: 404 });
  });
  const files = { "data/index.json.gz": spec.indexPath, "data/method_card.json": join(WEB, "data", "method_card.json") };
  const fakeFetch = async (url) => {
    const u = String(url).replace(/^https?:\/\/[^/]+\//, "").split(/[?#]/)[0];
    requests.push(u);
    if (u === "data/calibration.json") return calibrationResponse(spec);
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
  page.click = (el) => { el.click(); }; // detail is 0, like a keyboard activation
  page.mouseClick = (el) => { el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 })); };
  page.paste = (text) => {
    const input = document.getElementById("term-search");
    const ev = new window.Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(ev, "clipboardData", { value: { getData: () => text } });
    input.dispatchEvent(ev);
  };
  page.settled = () => { const s = document.getElementById("status"); return !/^Analyzing/.test(s.textContent); };
  // Run an action that schedules an analysis and wait until its result is on the page (or an error status replaced it).
  page.analysis = async (action) => {
    const before = page.renders;
    action();
    await page.waitFor(() => (page.renders > before || document.getElementById("status").classList.contains("error")) && page.settled(), 20000, "analysis");
    await sleep(5);
  };
  const summary = document.getElementById("summary");
  if (summary) new window.MutationObserver(() => { page.renders++; }).observe(summary, { childList: true });
  page.booted = async () => {
    await page.waitFor(() => /HPO/.test(document.getElementById("footer-versions").textContent) || document.getElementById("status").classList.contains("error"), 20000, "boot");
    if (!document.getElementById("results").hidden) await page.waitFor(page.settled, 5000, "first analysis");
    await sleep(30);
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

async function main() {
  const [name, specPath] = process.argv.slice(2);
  const spec = specPath ? JSON.parse(readFileSync(specPath, "utf8")) : {};
  if (!SCENARIOS[name]) throw new Error("unknown scenario " + name);
  const out = await SCENARIOS[name](spec);
  process.stdout.write(JSON.stringify(out));
  process.exit(0); // jsdom keeps timers alive
}
main().catch((e) => { process.stderr.write(String((e && e.stack) || e) + "\n"); process.exit(1); });
