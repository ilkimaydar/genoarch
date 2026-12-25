// Browser checks of web/report.html in headless Chrome over the DevTools protocol (IMP36). Run by hand; it is not part of the test suite.
//
//   node docs/impl/IMP36/browser_check.mjs web /path/to/chrome > browser_check.json
//
// It serves web/ on 127.0.0.1 only (any port), starts Chrome with a throw-away profile, loads the page at 320, 390, 768 and 1280 px and prints one JSON object:
// horizontal overflow, text contrast of every visible text node, target sizes (24 px; 44 px up to 860 px), the first Tab stop and the focus ring, the Tab order,
// where an evidence link moves focus, storage and cookies, every request the page made (all must be on the page's own origin) and any console message or
// policy violation. Needs Node 22 (global WebSocket and fetch). Research use only; the report it loads is the SYNTHETIC example.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawn } from "node:child_process";

const WEB = path.resolve(process.argv[2]);
const CHROME = process.argv[3];
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const served = [];
const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://x");
  const file = path.join(WEB, decodeURIComponent(url.pathname));
  served.push(url.pathname);
  if (!file.startsWith(WEB) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); res.end("no"); return; }
  res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const origin = "http://127.0.0.1:" + server.address().port;
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "imp36_prof_"));
const chrome = spawn(CHROME, ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-component-update", "--disable-background-networking", "--no-first-run",
  "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"], { stdio: "ignore" });
let port = 0;
for (let i = 0; i < 100 && !port; i++) {
  await new Promise((r) => setTimeout(r, 100));
  try { port = Number(fs.readFileSync(path.join(profile, "DevToolsActivePort"), "utf8").split("\n")[0]); } catch { /* not yet */ }
}
const version = await (await fetch("http://127.0.0.1:" + port + "/json/version")).json();
const targets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const waiting = new Map(); const events = [];
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); } else events.push(d); });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expression) => { const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400)); return r.result.result.value; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable"); await send("Network.enable");

const out = { chrome: version.Browser, widths: {} };
const probe = `(() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const parse = (s) => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(",").map(Number); return { c: p.slice(0, 3), a: p.length > 3 ? p[3] : 1 }; };
  const bgOf = (e) => { for (let n = e; n; n = n.parentElement) { const p = parse(getComputedStyle(n).backgroundColor); if (p && p.a > 0.99) return p.c; } return [255, 255, 255]; };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const low = []; let checked = 0, minRatio = 99;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    if (!t.nodeValue.trim()) continue; const e = t.parentElement; if (!e || !vis(e) || e.closest("script,style,noscript")) continue;
    const s = getComputedStyle(e); const fg = parse(s.color); if (!fg) continue;
    const px = parseFloat(s.fontSize), bold = Number(s.fontWeight) >= 700; const large = px >= 24 || (px >= 18.66 && bold);
    const r = ratio(fg.c, bgOf(e)); checked++; minRatio = Math.min(minRatio, r);
    if (r < (large ? 3 : 4.5)) low.push({ tag: e.tagName, cls: e.className, text: t.nodeValue.trim().slice(0, 40), ratio: Math.round(r * 100) / 100 });
  }
  const small = [];
  for (const e of document.querySelectorAll("a,button,input,select,textarea,summary,[tabindex]")) {
    if (!vis(e)) continue; const r = e.getBoundingClientRect(); const inline = getComputedStyle(e).display === "inline" && !e.closest("nav,.rp-toc,.rp-refs,.rp-table,.skip");
    if ((r.width < 24 || r.height < 24) && !inline) small.push({ tag: e.tagName, cls: e.className, w: Math.round(r.width), h: Math.round(r.height), text: (e.textContent || "").trim().slice(0, 30) });
  }
  const min44 = []; if (innerWidth <= 860) for (const e of document.querySelectorAll(".rp-btn,.rp-page input[type=file],.rp-toc a,.rp-refs a,.rp-table a")) { if (!vis(e)) continue; const r = e.getBoundingClientRect(); if (r.height < 44) min44.push({ cls: e.className, h: Math.round(r.height), w: Math.round(r.width) }); }
  const overflow = []; for (const e of document.body.querySelectorAll("*")) { if (!vis(e) || e.closest(".rp-scroll")) continue; const r = e.getBoundingClientRect(); if (r.right > innerWidth + 1) overflow.push({ tag: e.tagName, cls: e.className, right: Math.round(r.right) }); }
  const scrollers = [...document.querySelectorAll(".rp-scroll")].map((e) => ({ client: e.clientWidth, scroll: e.scrollWidth, focusable: e.tabIndex }));
  return { innerWidth, docScrollWidth: document.documentElement.scrollWidth, textNodesChecked: checked, minRatio: Math.round(minRatio * 100) / 100, lowContrast: low.slice(0, 8), lowCount: low.length,
    smallTargets: small.slice(0, 10), smallCount: small.length, under44: min44.slice(0, 6), under44Count: min44.length, overflow: overflow.slice(0, 6), overflowCount: overflow.length, scrollers };
})()`;

for (const width of [320, 390, 768, 1280]) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
  await send("Page.navigate", { url: origin + "/report.html" });
  await sleep(1200);
  out.widths[width] = await evaluate(probe);
}
await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: origin + "/report.html" });
await sleep(1200);
const key = (k) => send("Input.dispatchKeyEvent", { type: "keyDown", key: k, code: k === "Tab" ? "Tab" : "Enter", windowsVirtualKeyCode: k === "Tab" ? 9 : 13 }).then(() => send("Input.dispatchKeyEvent", { type: "keyUp", key: k, code: k === "Tab" ? "Tab" : "Enter", windowsVirtualKeyCode: k === "Tab" ? 9 : 13 }));
const active = `(() => { const e = document.activeElement; const s = getComputedStyle(e); return { tag: e.tagName, id: e.id, text: (e.textContent || "").trim().slice(0, 40), outlineWidth: s.outlineWidth, outlineStyle: s.outlineStyle, outlineColor: s.outlineColor, focusVisible: e.matches(":focus-visible") }; })()`;
await key("Tab"); out.firstTab = await evaluate(active);
await key("Enter"); await sleep(200); out.afterSkip = await evaluate(active);
// walk the tab order: count stops and list those that show no outline
const stops = []; await evaluate("document.body.focus(); document.activeElement.blur(); true");
for (let i = 0; i < 80; i++) { await key("Tab"); const a = await evaluate(active); stops.push(a); if (i > 3 && a.tag === "BODY") break; }
out.tabStops = stops.length; out.stopsWithoutOutline = stops.filter((s) => s.tag !== "BODY" && (s.outlineStyle === "none" || parseFloat(s.outlineWidth) < 2)).slice(0, 6);
out.firstStops = stops.slice(0, 4).map((s) => s.text || s.id);
// an evidence link moves focus inside the page
out.evidenceLink = await evaluate(`(() => { const a = document.querySelector("#rp-body .rp-refs a[href^='#']"); if (!a) return null; a.click(); const e = document.activeElement; return { href: a.getAttribute("href"), focusedId: e.id, matches: "#" + e.id === a.getAttribute("href") }; })()`);
out.storage = await evaluate(`({ local: localStorage.length, session: sessionStorage.length, cookie: document.cookie })`);
out.headings = await evaluate(`[...document.querySelectorAll("h1,h2")].map((h) => h.tagName + ":" + h.textContent.trim().slice(0, 40))`);
out.printMedia = null;
// requests and console
const reqs = events.filter((e) => e.method === "Network.requestWillBeSent").map((e) => new URL(e.params.request.url).origin + new URL(e.params.request.url).pathname);
out.requestsOffOrigin = reqs.filter((u) => !u.startsWith(origin));
out.requestCount = reqs.length;
out.requestPaths = [...new Set(reqs.map((u) => u.replace(origin, "")))].sort();
out.consoleOrViolations = events.filter((e) => (e.method === "Runtime.consoleAPICalled") || (e.method === "Runtime.exceptionThrown") || (e.method === "Log.entryAdded" && ["error", "warning"].includes(e.params.entry.level))).map((e) => e.method + ":" + JSON.stringify(e.params).slice(0, 200));
console.log(JSON.stringify(out, null, 1));
ws.close(); chrome.kill("SIGTERM"); server.close();
setTimeout(() => process.exit(0), 500);
