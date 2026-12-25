// Shared jsdom harness for the SI1 screen tests (IMP100). Every case is SYNTHETIC, not a real person. Nothing leaves this process.
// It boots a real page of web/ with its own scripts; the network, storage, console, clock and window.open are stubs that record any use, so a test can prove
// that a page made no request, wrote nothing and logged nothing (SI1 acceptance tests AT6 and AT7, tasks SI1-T16 and SI1-T18).
// jsdom is found through GENOARCH_JSDOM_PREFIX (a folder that holds node_modules/jsdom) or tests/js/node_modules; without it the tests skip with a message.
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
export const root = path.resolve(here, "..", "..");
const prefix = [process.env.GENOARCH_JSDOM_PREFIX, here].find((p) => p && fs.existsSync(path.join(p, "node_modules", "jsdom", "package.json")));
export const JSDOM = prefix ? createRequire(path.join(prefix, "x.js"))("jsdom").JSDOM : null;
export const CANARY = "CANARY-" + "7f3a91c2-synthetic";

export function read(rel) { return fs.readFileSync(path.join(root, rel), "utf8"); }
export function screenFiles(name) {
  return { html: "web/si1_" + name + ".html", data: "web/js/si1_" + name + "_data.js", core: "web/js/si1_core.js", screen: "web/js/si1_" + name + ".js" };
}

// The page without its script tags (removed through the DOM, not with a pattern); the test evaluates the three scripts itself, in the page's own order.
function htmlWithoutScripts(rel) {
  const page = new JSDOM(read(rel));
  page.window.document.querySelectorAll("script").forEach((n) => n.remove());
  const html = page.serialize();
  page.window.close();
  return html;
}

/* opts: auto (true runs the page's own start-up as a browser would; default calls the screen's start function), data (an object that replaces the embedded data),
   noData (true leaves the data script out), url. Returns {w, doc, log, start, result}. */
export async function bootPage(name, opts = {}) {
  const f = screenFiles(name);
  const dom = new JSDOM(htmlWithoutScripts(f.html), { url: opts.url || "http://127.0.0.1:8123/si1_" + name + ".html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [], timers: [], navigations: [] };
  for (const n of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[n] = function () { log.net.push(n); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  const realTimeout = w.setTimeout;
  w.setTimeout = (...a) => { log.timers.push("setTimeout"); return realTimeout.apply(w, a); };
  w.setInterval = () => { log.timers.push("setInterval"); return 0; };
  const cookieBefore = w.document.cookie;
  if (!opts.auto) w.GenoarchSi1NoBoot = true;
  if (!opts.noData) {
    if (opts.data) { w.eval("globalThis.GenoarchSi1Data = {};"); w.GenoarchSi1Data[name] = JSON.parse(JSON.stringify(opts.data)); } else w.eval(read(f.data));
  }
  w.eval(read(f.core));
  w.eval(read(f.screen));
  if (opts.auto && w.document.readyState !== "complete") await new Promise((r) => w.addEventListener("load", () => r(), { once: true }));
  const api = Object.keys(w).find((k) => /^GenoarchSi1[A-Z]/.test(k) && k !== "GenoarchSi1Core" && k !== "GenoarchSi1Data" && k !== "GenoarchSi1NoBoot");
  const start = () => w[api].start();
  const result = opts.auto ? null : (opts.noStart ? null : start());
  return { w, doc: w.document, log, start, result, api: w[api], cookieChanged: () => w.document.cookie !== cookieBefore, close: () => w.close() };
}

export function visibleText(doc) { return (doc.body.textContent || "").replace(/\s+/g, " ").trim(); }

export function type(w, el, value) {
  el.value = value;
  el.dispatchEvent(new w.Event("input", { bubbles: true }));
  el.dispatchEvent(new w.Event("change", { bubbles: true }));
}

/* The canary test of SI1 AT7: type a canary string into every text field, tick and untick every box, press every button, and report where the string went. */
export function canaryTour(w, doc, log) {
  for (const el of doc.querySelectorAll("input[type=text], select")) {
    if (el.tagName === "SELECT") { if (el.options.length > 1) type(w, el, el.options[el.options.length - 1].value); } else type(w, el, CANARY);
  }
  for (const el of doc.querySelectorAll("input[type=checkbox], input[type=radio]")) el.click();
  for (const el of doc.querySelectorAll("button")) el.click();
  const where = [];
  if (log.net.length) where.push("network: " + log.net.join(","));
  if (log.storage.some((s) => JSON.stringify(s).includes(CANARY))) where.push("storage");
  if (log.console.some((s) => s.includes(CANARY))) where.push("console");
  if (log.opened.length) where.push("window.open");
  if (doc.cookie && doc.cookie.includes(CANARY)) where.push("cookie");
  if (w.location.href.includes(CANARY) || w.location.hash.includes(CANARY)) where.push("address");
  return where;
}
