// DOM checks of web/structure.html (the structure viewer page) under jsdom.
// Usage: node tests/js/structview_dom_check.mjs        (prints one JSON object on stdout; tests/js/test_structview_dom.py asserts on it)
//
// jsdom is not a dependency of the repository (see tests/js/conftest.py): GENOARCH_JSDOM_PREFIX names the prefix that holds node_modules/jsdom,
// default /tmp/imp08_jsdom. The page is booted from the real web/structure.html and its scripts. Only the environment is replaced:
//   - every network API (fetch, XMLHttpRequest, WebSocket, EventSource, sendBeacon) is a recorder that fails, and the request interceptor answers the page's
//     own five files from web/ and everything else with an empty 404 and a record, so no socket is opened and "requests" shows what the page asked for;
//   - the canvas has no drawing library in jsdom, so getContext returns a recording stand-in; the drawing calls it receives are counted, not looked at.
// All inputs are the SYNTHETIC fixtures of the page itself, or strings written here.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const WEB = join(ROOT, "web");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const jsdomModule = () => createRequire(join(process.env.GENOARCH_JSDOM_PREFIX || "/tmp/imp08_jsdom", "noop.js"))("jsdom");

async function boot() {
  const { JSDOM, VirtualConsole, requestInterceptor } = jsdomModule();
  const errors = [], requests = [], net = [], draw = { calls: 0, sets: [] };
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  vc.on("error", (...a) => errors.push(a.map(String).join(" ")));
  const intercept = requestInterceptor((request) => {
    const path = new URL(request.url).pathname.replace(/^\//, "");
    requests.push(path);
    if (/^(js\/[a-z_]+\.js|css\/[a-z]+\.css|data\/structure_fixtures\/fixtures\.js)$/.test(path)) {
      const type = path.endsWith(".js") ? "application/javascript" : "text/css";
      return new Response(readFileSync(join(WEB, path)), { status: 200, headers: { "Content-Type": type } });
    }
    return new Response("not found", { status: 404 });
  });
  const FUNCS = new Set(["setTransform", "setLineDash", "fillRect", "strokeRect", "clearRect", "beginPath", "moveTo", "lineTo", "arc", "stroke", "fill", "fillText"]);
  const ctx = new Proxy({}, { get(t, k) { if (k === "measureText") return (s) => ({ width: String(s).length * 6 }); if (FUNCS.has(k)) return () => { draw.calls += 1; }; return t[k]; },
    set(t, k, v) { if (k === "fillStyle" || k === "strokeStyle") draw.sets.push(String(v)); t[k] = v; return true; } });
  const dom = new JSDOM(readFileSync(join(WEB, "structure.html"), "utf8"), {
    url: "http://127.0.0.1:8765/structure.html", runScripts: "dangerously", resources: { interceptors: [intercept] }, pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(window) {
      const refuse = (name) => (...a) => { net.push(`${name} ${a.length ? String(a[0]).slice(0, 80) : ""}`.trim()); throw new Error(`${name} is not allowed here`); };
      window.fetch = refuse("fetch"); window.XMLHttpRequest = refuse("XMLHttpRequest"); window.WebSocket = refuse("WebSocket"); window.EventSource = refuse("EventSource");
      Object.defineProperty(window.navigator, "sendBeacon", { value: refuse("sendBeacon"), configurable: true });
      window.HTMLCanvasElement.prototype.getContext = function () { return ctx; };
    },
  });
  const { window } = dom, { document } = window;
  await new Promise((resolve) => { if (document.readyState === "complete") resolve(); else window.addEventListener("load", resolve); setTimeout(resolve, 6000); });
  const loadRequests = requests.length;
  const $ = (id) => document.getElementById(id), txt = (id) => ($(id) ? $(id).textContent.replace(/\s+/g, " ").trim() : null);
  return { dom, window, document, errors, requests, net, draw, loadRequests, $, txt };
}

function tabbables(document) {
  const out = [];
  for (const el of document.querySelectorAll("a[href], button, input, select, textarea, summary, [tabindex]")) {
    if (el.disabled || el.closest("[hidden]") || el.type === "hidden") continue;
    const ti = el.getAttribute("tabindex");
    if (ti !== null && Number(ti) < 0) continue;
    if (el.tagName === "SUMMARY" && el.parentElement && el.parentElement.tagName === "DETAILS" && el.parentElement.querySelector("summary") !== el) continue;
    out.push(el.id || `${el.tagName.toLowerCase()}.${el.className || el.getAttribute("href") || el.getAttribute("data-act") || el.getAttribute("data-example") || ""}`);
  }
  return out;
}

const out = { scenarios: {} };
const P = await boot();
const { window, document, $, txt } = P;
const view = () => ({
  status: txt("sv-status"), error: txt("sv-error"), warnings: txt("sv-warnings"), kind: txt("sv-kindline"), kind_attr: $("sv-kindline").getAttribute("data-kind"),
  banner_hidden: $("sv-banner").hidden, banner_title: $("sv-banner-title") ? txt("sv-banner-title") : null, banner: txt("sv-banner"),
  stage_hidden: $("sv-stage-wrap").hidden, nograph_hidden: $("sv-nograph").hidden, nograph: txt("sv-nograph"), desc: txt("sv-desc"), cam: txt("sv-cam"),
  aria_label: $("sv-canvas").getAttribute("aria-label"), legend: txt("sv-legend"), sites: txt("sv-sites"), prov: txt("sv-prov"), flags: txt("sv-flags"), flags_hidden: $("sv-flags").hidden,
  interest: txt("sv-interest"), ligands: txt("sv-ligands"), allres_rows: document.querySelectorAll("#sv-allres tbody tr").length, draw_calls: P.draw.calls,
  site_toggles: [...document.querySelectorAll("#sv-sitetoggles input")].map((i) => i.id), colour: [...document.querySelectorAll("input[name='sv-colour']")].find((r) => r.checked)?.value,
  resout: txt("sv-resout"),
});

// 1. before anything is loaded
out.scenarios.initial = { ...view(), examples: [...document.querySelectorAll("#sv-examples button")].map((b) => b.getAttribute("data-example")), load_requests: P.requests.slice(), page_errors: P.errors.slice(),
  has_privacy_line: /stays in your browser|never leaves|does not leave|nothing leaves/i.test(txt("sv-privacy-h") + " " + document.querySelector("main").textContent.replace(/\s+/g, " ")),
  has_ruo: /Research use only; not clinical advice\./.test(document.body.textContent), identifier_fields: [...document.querySelectorAll("input, textarea, select")].map((e) => `${e.id} ${e.name || ""} ${e.getAttribute("autocomplete") || ""}`) };

// 2. every synthetic example
out.scenarios.examples = {};
for (const id of ["helix", "sheet", "complex_pdb", "complex_cif", "p0syn1", "p0syn2", "no_structure", "class_d"]) {
  const b = document.querySelector(`[data-example="${id}"]`);
  b.focus(); b.click();
  out.scenarios.examples[id] = { ...view(), focus_kept: document.activeElement === b };
}

// 2b. the picture follows the origin: the same file read as a prediction is drawn with the four band colours
{
  document.querySelector('[data-example="complex_pdb"]').click();
  const before = P.draw.sets.length, sel = $("sv-kind"); sel.value = "predicted"; sel.dispatchEvent(new window.Event("change", { bubbles: true }));
  const used = new Set(P.draw.sets.slice(before).map((s) => s.toLowerCase()));
  out.scenarios.kind_change = { colours: [...used].sort(), bands: Object.values(window.StructView.PALETTES.standard.bands).map((s) => s.toLowerCase()), legend: txt("sv-legend"), radio: [...document.querySelectorAll("input[name='sv-colour']")].find((r) => r.checked)?.value };
  sel.value = "auto"; sel.dispatchEvent(new window.Event("change", { bubbles: true }));
  out.scenarios.kind_back = { radio: [...document.querySelectorAll("input[name='sv-colour']")].find((r) => r.checked)?.value, kind: txt("sv-kindline") };
  sel.value = "predicted"; sel.dispatchEvent(new window.Event("change", { bubbles: true }));
  document.querySelector('[data-example="helix"]').click();
  out.scenarios.kind_reset = { select: $("sv-kind").value, kind: txt("sv-kindline"), colour: [...document.querySelectorAll("input[name='sv-colour']")].find((r) => r.checked)?.value };
}

// 3. keyboard on the stage (p0syn1)
document.querySelector('[data-example="p0syn1"]').click();
out.scenarios.tab_order_loaded = tabbables(document);
const stage = $("sv-stage"); stage.focus();
const key = (k, extra) => { const ev = new window.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true, ...(extra || {}) }); stage.dispatchEvent(ev); return { key: k, prevented: ev.defaultPrevented, status: txt("sv-status") }; };
out.scenarios.keys = [key("ArrowRight"), key("ArrowLeft", { shiftKey: true }), key("ArrowUp"), key("+"), key("-"), key("0"), key("Home"), key("Tab"), key("ArrowRight", { ctrlKey: true }), key("ArrowRight", { metaKey: true }), key("a"), key("Enter")];
key("ArrowRight"); out.scenarios.after_key_draw_calls = P.draw.calls;
await sleep(320); // the description follows the view after a short pause
out.scenarios.after_keys = { desc: txt("sv-desc"), cam: txt("sv-cam"), aria_label: $("sv-canvas").getAttribute("aria-label") };
{
  const before = P.draw.calls, ev = new window.WheelEvent("wheel", { deltaY: -120, bubbles: true, cancelable: true });
  $("sv-stage").blur(); const unfocused = $("sv-stage").dispatchEvent(ev); // returns false when default was prevented
  $("sv-stage").focus(); const ev2 = new window.WheelEvent("wheel", { deltaY: -120, bubbles: true, cancelable: true }); $("sv-stage").dispatchEvent(ev2);
  out.scenarios.wheel = { prevented_when_not_focused: !unfocused, prevented_when_focused: ev2.defaultPrevented, status: txt("sv-status"), drew: P.draw.calls > before };
}
{
  const btns = [...document.querySelectorAll("#sv-controls button[data-act]")];
  const acts = btns.map((b) => b.getAttribute("data-act")), names = btns.map((b) => (b.getAttribute("aria-label") || b.textContent).replace(/\s+/g, " ").trim());
  btns.find((b) => b.getAttribute("data-act") === "yaw+").click();
  out.scenarios.buttons = { acts, names, after_click_status: txt("sv-status") };
}

// 4. palette, colouring, site toggles, residue form
{
  const sel = $("sv-palette"); sel.value = "contrast"; sel.dispatchEvent(new window.Event("change", { bubbles: true }));
  const strokes = [...document.querySelectorAll("#sv-legend svg line")].map((l) => l.getAttribute("stroke")), rects = [...document.querySelectorAll("#sv-legend svg rect")].map((r) => r.getAttribute("fill"));
  out.scenarios.palette = { value: sel.value, strokes, rects, status: txt("sv-status"), legend_items: document.querySelectorAll("#sv-legend li").length,
    expected: (({ casing, uniform, gap, background }) => ({ casing, uniform, gap, background }))(window.StructView.PALETTES.contrast), svg_children_ok: [...document.querySelectorAll("#sv-legend svg")].every((s) => s.getAttribute("aria-hidden") === "true") };
  sel.value = "standard"; sel.dispatchEvent(new window.Event("change", { bubbles: true }));
  document.getElementById("sv-colour-chain").click(); const chain = { legend: txt("sv-legend"), checked: document.getElementById("sv-colour-chain").checked };
  document.getElementById("sv-colour-uniform").click(); const uniform = { legend: txt("sv-legend") };
  out.scenarios.colour = { chain, uniform };
  const cb = $("sv-site-1"); cb.click(); const off = { checked: cb.checked, status: txt("sv-status") }; cb.click();
  out.scenarios.site_toggle = { off, on_checked: $("sv-site-1").checked, toggles: [...document.querySelectorAll("#sv-sitetoggles label")].map((l) => l.textContent.trim()) };
  const form = $("sv-resform"), submit = (v) => { $("sv-resnum").value = v; form.dispatchEvent(new window.Event("submit", { bubbles: true, cancelable: true })); return txt("sv-resout"); };
  out.scenarios.residue = { found: submit("212"), selected_in_table: txt("sv-interest"), absent: submit("5000"), bad: submit("abc"), gap: submit("100") };
}

// 5. input that is not a structure, then a good one, then a hostile title and message, then clear
{
  const paste = (text) => { $("sv-paste").value = text; $("sv-paste-go").click(); return view(); };
  out.scenarios.bad_input = paste("this is a note, not a structure");
  out.scenarios.bad_input_after_good = (() => { document.querySelector('[data-example="helix"]').click(); const v = paste("ATOM      1  CA  ALA A   1       0.000   0.000   0.000  1.00 bad"); return v; })();
  const pdb = ["TITLE     <img src=x onerror=\"window.__pwned=1\"> <b>bold</b>", "REMARK 999 <script>window.__pwned=2</script>"];
  for (let i = 0; i < 6; i++) pdb.push(`ATOM  ${String(i + 1).padStart(5)}  CA  ALA A${String(i + 1).padStart(4)}    ${(3.8 * i).toFixed(3).padStart(8)}${"0.000".padStart(8)}${"0.000".padStart(8)}${"1.00".padStart(6)}${"50.00".padStart(6)}           C`);
  const before = { img: document.querySelectorAll("img").length, script: document.querySelectorAll("script").length, bold: document.querySelectorAll("b").length };
  const good = paste(pdb.join("\n"));
  const s10 = JSON.stringify({ gate: { answered: false, stopped_at: "structure", reason: "below_threshold", detail_code: "low_structural_confidence", message: "<img src=x onerror=\"window.__pwned=3\"><b>message</b>" }, structure: null, sites: [], provenance: {} });
  $("sv-s10-paste").value = s10; $("sv-s10-go").click();
  out.scenarios.hostile = { good_status: good.status, prov: txt("sv-prov"), banner: txt("sv-banner"), banner_title: txt("sv-banner-title"), pwned: window.__pwned === undefined ? null : window.__pwned,
    added: { img: document.querySelectorAll("img").length - before.img, script: document.querySelectorAll("script").length - before.script, bold: document.querySelectorAll("b").length - before.bold },
    banner_children: [...$("sv-banner").querySelectorAll("*")].map((e) => e.tagName.toLowerCase()) };
  const bad = (t) => { $("sv-s10-paste").value = t; $("sv-s10-go").click(); return { error: txt("sv-error"), banner_hidden: $("sv-banner").hidden }; };
  out.scenarios.bad_s10 = bad("{not json");
  // a file over the size limit: the page refuses it before reading and leaves nothing of the earlier file on screen
  const fakeFile = (size) => ({ size, name: "x", text: () => Promise.reject(new Error("must not be read")) });
  const pick = (id, size) => { const input = $(id); Object.defineProperty(input, "files", { value: [fakeFile(size)], configurable: true }); input.dispatchEvent(new window.Event("change", { bubbles: true })); };
  document.querySelector('[data-example="p0syn1"]').click();
  pick("sv-file", 10500000);
  const big_coords = { error: txt("sv-error"), status: txt("sv-status"), stage_hidden: $("sv-stage-wrap").hidden, desc: txt("sv-desc") };
  document.querySelector('[data-example="p0syn1"]').click();
  pick("sv-s10-file", 2000000);
  out.scenarios.too_large = { coordinates: big_coords, s10: { error: txt("sv-error"), status: txt("sv-status"), banner_hidden: $("sv-banner").hidden, sites: txt("sv-sites"), toggles: document.querySelectorAll("#sv-sitetoggles input").length, stage_hidden: $("sv-stage-wrap").hidden } };
  $("sv-clear").click(); out.scenarios.cleared = { ...view(), pastes: [$("sv-paste").value, $("sv-s10-paste").value] };
}

// 6. structure of the page that a keyboard or screen reader user meets
out.scenarios.page = {
  tab_order: tabbables(document), lang: document.documentElement.getAttribute("lang"), title: document.title,
  canvas: { role: $("sv-canvas").getAttribute("role"), describedby: $("sv-canvas").getAttribute("aria-describedby"), label: $("sv-canvas").getAttribute("aria-label") },
  stage: { tabindex: $("sv-stage").getAttribute("tabindex"), role: $("sv-stage").getAttribute("role"), label: $("sv-stage").getAttribute("aria-label") },
  live: { status: [$("sv-status").getAttribute("role"), $("sv-status").getAttribute("aria-live")], desc: $("sv-desc").getAttribute("aria-live"), error: $("sv-error").getAttribute("role") },
  keymap_rows: [...document.querySelectorAll("#sv-keymap tr")].map((r) => [...r.children].map((c) => c.textContent.replace(/\s+/g, " ").trim())),
  landmarks: { main: document.querySelectorAll("main").length, nav: document.querySelectorAll("nav").length, header: document.querySelectorAll("header").length, footer: document.querySelectorAll("footer").length },
  headings: [...document.querySelectorAll("h1,h2,h3")].map((h) => [h.tagName, h.textContent.replace(/\s+/g, " ").trim()]),
  nav_hrefs: [...document.querySelectorAll("nav a")].map((a) => a.getAttribute("href")),
};

// 7. what the page did to the outside
out.requests_after_load = P.requests.slice(P.loadRequests);
out.network_attempts = P.net;
out.storage = { local: window.localStorage.length, session: window.sessionStorage.length, cookie: document.cookie };
out.page_errors = P.errors;
console.log(JSON.stringify(out));
window.close();
process.exit(0);
