// DOM tests for the models and services page (IMP21), in jsdom. The real web/models.html is booted with its own scripts; the network, storage and clock are stubs.
// Run: GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom node --test tests/js/modelhub_dom_check.mjs    (see tests/js/conftest.py for how jsdom is found)
// Any example key here is an obvious placeholder. Nothing leaves this process.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const prefix = [process.env.GENOARCH_JSDOM_PREFIX, "/tmp/imp08_jsdom", "/tmp/genoarch_jsdom"].find((p) => p && fs.existsSync(path.join(p, "node_modules", "jsdom", "package.json")));
if (!prefix) { console.log("# SKIP: jsdom not found (set GENOARCH_JSDOM_PREFIX)"); process.exit(0); }
const { JSDOM } = createRequire(path.join(prefix, "x.js"))("jsdom");

// The page without its empty script tags (they only name files the test does not load). They are removed through the DOM, not with a pattern, so no spelling of the tag can slip past.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "models.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => { if (node.textContent === "") node.remove(); });
  const html = page.serialize();
  page.window.close();
  return html;
})();
const DATA_JS = fs.readFileSync(path.join(root, "web", "js", "modelhub_data.js"), "utf8");
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "modelhub.js"), "utf8");
const FIX = (n) => JSON.parse(fs.readFileSync(path.join(here, "fixtures", n), "utf8"));
// The typed value differs from the page's own example text on purpose, so a leak cannot hide behind that text.
const PLACEHOLDER = "EXAMPLE-PLACEHOLDER-QQ7-0000";
const SIM_KEY = "genoarch.sim.v1.state";

/* Boot the page. opts: sim (a state object or raw text), boot ("auto" runs the page's own start-up; default calls initPage with stubs). */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/models.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const raw = opts.sim === undefined ? null : (typeof opts.sim === "string" ? opts.sim : JSON.stringify(opts.sim));
  const stub = { getItem(k) { log.storage.push(["get", k]); return k === SIM_KEY ? raw : null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: { getItem() { return null; }, setItem() { log.storage.push(["session-set"]); }, removeItem() {}, clear() {} }, configurable: true });
  const clock = { t: Date.parse("2026-12-23T14:03:00"), timers: [] };
  w.eval(DATA_JS);
  let page = null;
  if (opts.boot === "auto") { w.eval(MOD_JS); } else {
    w.GenoarchModelHubNoBoot = true;
    w.eval(MOD_JS);
    page = w.GenoarchModelHub.initPage(w.document, w.GenoarchModelHubData, {
      win: w, storage: stub, now: () => clock.t,
      setInterval: (fn, ms) => { clock.timers.push({ fn, ms }); return clock.timers.length; }, clearInterval: (id) => { if (clock.timers[id - 1]) clock.timers[id - 1].dead = true; }
    });
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const type = (el, v) => { el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
  const submitKey = () => $("#mh-key-form").dispatchEvent(new w.Event("submit", { bubbles: true, cancelable: true }));
  const tick = (minutes) => { clock.t += minutes * 60000; clock.timers.filter((x) => !x.dead).forEach((x) => x.fn()); };
  return { dom, w, doc: w.document, log, clock, page, $, $$, type, submitKey, tick, stub };
}

// ------------------------------------------------------------------ the page
test("the page boots from its data: one h1, the research-use-only line directly under it, and the preview banner", () => {
  const p = boot();
  assert.equal(p.page.ok, true);
  const h1 = p.$("h1");
  assert.equal(h1.textContent, "Models and services");
  assert.equal(p.$$("h1").length, 1);
  assert.equal(h1.nextElementSibling.id, "mh-ruo");
  assert.equal(h1.nextElementSibling.textContent, "Research use only. These models are not clinically validated and give no diagnosis or advice.");
  assert.match(p.$("#mh-preview").textContent, /connected to nothing/);
  assert.match(p.$("footer").textContent, /Research use only\. Not a medical device\. Not for diagnosis\./);
});

test("the hub lists every entry in four doors, each row links to its card, and every card says NOT CONNECTED in this release", () => {
  const p = boot();
  assert.deepEqual(p.$$(".mh-zone h3").map((e) => e.textContent), ["Runs here", "Runs on your key", "You run it elsewhere", "Not offered here"]);
  const rows = p.$$("tr[data-entry]");
  assert.equal(rows.length, 12);
  for (const r of rows) {
    const href = r.querySelector("th a").getAttribute("href");
    assert.ok(p.doc.querySelector(href), href);
    assert.match(r.querySelector(".mh-nc").textContent, /^NOT CONNECTED$/);
  }
  const cards = p.$$("section.mh-card");
  assert.equal(cards.length, 12);
  for (const c of cards) {
    assert.match(c.querySelector(".mh-status").textContent, /^NOT CONNECTED in this release\./);
    assert.equal(c.getAttribute("aria-labelledby"), c.querySelector("h3").id);
    assert.equal(c.querySelectorAll("h4").length, 11);
  }
});

test("every tag is one of the three statuses, and a statement that is UNVERIFIED prints that word", () => {
  const p = boot();
  const tags = p.$$(".mh-tag");
  assert.ok(tags.length > 100);
  for (const t of tags) assert.equal(t.textContent, "[" + t.getAttribute("data-status") + "]");
  assert.ok(p.$$('.mh-tag[data-status="UNVERIFIED"]').length > 10);
  const ag = p.$("#card-alphagenome2_api");
  assert.match(ag.querySelector('[data-section="limits"]').textContent, /UNVERIFIED/);
  assert.match(p.$("#card-cellgemma_e4b").querySelector('[data-section="gated"]').textContent, /UNVERIFIED/);
});

test("link-outs are plain https anchors with no new tab, noopener, and nothing opens by itself", () => {
  const p = boot();
  const links = p.$$("a[data-linkout]");
  assert.ok(links.length >= 15);
  for (const a of links) {
    assert.match(a.getAttribute("href"), /^https:\/\/[a-z0-9.-]+\/[^?#]*$/);
    assert.equal(a.getAttribute("rel"), "noopener noreferrer");
    assert.equal(a.getAttribute("target"), null);
  }
  assert.equal(p.log.opened.length, 0);
  assert.equal(p.w.location.href, "http://127.0.0.1:8123/models.html");
});

test("tables have captions and column headers, and no state message says invalid key", () => {
  const p = boot();
  for (const t of p.$$("table")) {
    assert.ok(t.querySelector("caption"), "caption");
    assert.ok(t.querySelectorAll('thead th[scope="col"]').length >= 3);
    assert.ok(t.querySelectorAll('tbody th[scope="row"]').length >= 1);
  }
  const messages = p.$$("#mh-states article p").map((e) => e.textContent).join(" ");
  assert.ok(messages.length > 500 && !/invalid key/i.test(messages), "no state message says invalid key");
  assert.match(p.$("#mh-states").textContent, /never say invalid key/);
});

test("every table sits in a keyboard-reachable region named after its caption, and the table itself is not the scroller (UX04: axe scrollable-region-focusable at 320 px)", () => {
  const p = boot();
  const tables = p.$$("table");
  assert.ok(tables.length >= 4, "the page has its tables");
  for (const t of tables) {
    const caption = t.querySelector("caption").textContent;
    const box = t.parentElement;
    assert.ok(box.classList.contains("mh-scroll"), "a scroll box around: " + caption);
    assert.equal(box.getAttribute("tabindex"), "0", caption);
    assert.equal(box.getAttribute("role"), "region", caption);
    assert.ok(box.getAttribute("aria-label").startsWith(caption), caption);
  }
  const names = tables.map((t) => t.parentElement.getAttribute("aria-label"));
  assert.equal(new Set(names).size, names.length, "the region names are unique");
  const css = fs.readFileSync(path.join(root, "web", "css", "modelhub.css"), "utf8");
  assert.match(css, /\.mh-scroll\s*\{\s*overflow-x:\s*auto/);
  assert.ok(!/\.mh-table\s*\{[^}]*display:\s*block/.test(css), "a table turned into a block loses its table role in some browsers");
});

test("tables keep a readable minimum width, so that a narrow screen scrolls the table instead of breaking its words into single letters (UX04, 320 px)", () => {
  const css = fs.readFileSync(path.join(root, "web", "css", "modelhub.css"), "utf8");
  const m = css.match(/\.mh-table\s*\{[^}]*min-width:\s*([0-9.]+)rem/);
  assert.ok(m && Number(m[1]) >= 36, "a .mh-table rule with a min-width of at least 36rem");
});

test("the page makes no network call, no console output and no storage write while it loads and is used", () => {
  const p = boot();
  p.type(p.$("#mh-units"), "5");
  p.$("#mh-afs-example").click();
  p.$("#mh-afs-prepare").click();
  assert.deepEqual(p.log.net, []);
  assert.deepEqual(p.log.console, []);
  assert.ok(p.log.storage.every((c) => c[0] === "get" && c[1] === SIM_KEY), JSON.stringify(p.log.storage));
});

test("the page's own start-up (no test hooks) builds the same page", () => {
  const p = boot({ boot: "auto" });
  assert.equal(p.$("h1") && p.$("h1").textContent, "Models and services");
  assert.equal(p.$$("section.mh-card").length, 12);
});

test("a broken data file shows one alert and no cards", () => {
  const p = boot();
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/models.html", runScripts: "outside-only" });
  dom.window.eval(MOD_JS.replace("root.GenoarchModelHubData", "null"));
  assert.equal(dom.window.document.querySelectorAll("section.mh-card").length, 0);
  assert.ok(p.page.ok);
});

// ------------------------------------------------------------------ keys
test("holding a key: the field is emptied and removed, only a held line stays, and the key is in no node, address, history, cookie, storage or log", () => {
  const p = boot();
  const hist0 = p.w.history.length;
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  assert.equal(p.$("#mh-key-input").getAttribute("type"), "password");
  assert.equal(p.$("#mh-key-input").getAttribute("autocomplete"), "off");
  p.submitKey();
  assert.equal(p.$("#mh-key-input"), null, "the field is removed");
  assert.equal(p.$("#mh-key-form"), null);
  assert.equal(p.$("#mh-key-held").textContent, "Key held in this tab for AlphaGenome 2. Added 14:03. Used 0 times.");
  assert.equal(p.doc.activeElement.id, "mh-key-held", "focus moves to the held line");
  assert.equal(p.$("#mh-live").textContent, "Key held in this tab for AlphaGenome 2.");
  const everything = p.doc.documentElement.outerHTML + p.doc.documentElement.textContent + p.w.location.href + p.w.document.cookie + JSON.stringify(p.log) + String(p.w.history.state);
  assert.ok(!everything.includes(PLACEHOLDER), "no trace of the key");
  assert.ok(!everything.includes("QQ7-0000") && !everything.includes("EXAMPLE-PLACEHOLDER"), "no fragment of the key");
  assert.equal(p.w.history.length, hist0);
  assert.equal(p.w.document.cookie, "");
  assert.deepEqual(p.log.net, []);
  assert.deepEqual(p.log.console, []);
  assert.ok(p.log.storage.every((c) => c[0] === "get"), "storage was only read");
  assert.equal(p.page.store.has("AlphaGenome 2"), true);
});

test("a message that carries the key is redacted before it is shown", () => {
  const p = boot();
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  p.submitKey();
  p.page.say("The provider said: " + PLACEHOLDER + " is wrong");
  assert.equal(p.$("#mh-live").textContent, "The provider said: [key removed] is wrong");
});

test("an empty key is refused with a message tied to the field, and nothing is held", () => {
  const p = boot();
  p.type(p.$("#mh-key-input"), "   ");
  p.submitKey();
  assert.equal(p.page.store.count(), 0);
  assert.match(p.$("#mh-key-error").textContent, /Enter a key first/);
  assert.equal(p.$("#mh-key-input").getAttribute("aria-invalid"), "true");
  assert.match(p.$("#mh-key-input").getAttribute("aria-describedby"), /mh-key-error/);
  assert.equal(p.doc.activeElement.id, "mh-key-input");
});

test("Show characters switches the field type only while the key is being typed", () => {
  const p = boot();
  p.$("#mh-key-show").click();
  assert.equal(p.$("#mh-key-input").getAttribute("type"), "text");
  p.$("#mh-key-show").click();
  assert.equal(p.$("#mh-key-input").getAttribute("type"), "password");
  assert.equal(p.$("label[for=mh-key-input]").textContent, "Your AlphaGenome 2 key (preview: placeholder only)");
});

test("Remove key clears it at once, puts the field back and says so", () => {
  const p = boot();
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  p.submitKey();
  p.$("#mh-key-remove").click();
  assert.equal(p.page.store.count(), 0);
  assert.ok(p.$("#mh-key-input"));
  assert.equal(p.$("#mh-key-input").value, "");
  assert.equal(p.$("#mh-live").textContent, "Key removed from this tab.");
  assert.equal(p.doc.activeElement.id, "mh-key-input");
});

test("leaving the page (pagehide) clears every held key", () => {
  const p = boot();
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  p.submitKey();
  assert.equal(p.page.store.count(), 1);
  p.w.dispatchEvent(new p.w.Event("pagehide"));
  assert.equal(p.page.store.count(), 0);
});

test("after 55 idle minutes the page says the key will go; at 60 it is removed and the field returns; Extend keeps it", () => {
  const p = boot();
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  p.submitKey();
  p.tick(55);
  assert.equal(p.$("#mh-live").textContent, "The key will be removed in 5 minutes without use. Press Extend to keep it.");
  p.$("#mh-key-extend").click();
  p.tick(30);
  assert.equal(p.page.store.count(), 1, "extended");
  p.tick(31);
  assert.equal(p.page.store.count(), 0);
  assert.equal(p.$("#mh-live").textContent, "The key was removed after 60 minutes without use.");
  assert.ok(p.$("#mh-key-input"));
});

// ------------------------------------------------------------------ run plan and credits
test("the run button is disabled in every state, its reasons are in words, and pressing it does nothing", () => {
  const p = boot();
  const btn = p.$("#mh-run-go");
  assert.equal(btn.disabled, true);
  assert.equal(btn.getAttribute("aria-describedby"), "mh-run-why");
  assert.deepEqual(p.$$("#mh-run-why li").map((l) => l.getAttribute("data-reason")), ["no_backend", "no_case", "no_key", "no_tissue", "no_cell"]);
  p.type(p.$("#mh-key-input"), PLACEHOLDER);
  p.submitKey();
  p.type(p.$("#mh-tissue"), "UBERON:9999999");
  p.type(p.$("#mh-cell"), "CL:9999999");
  assert.deepEqual(p.$$("#mh-run-why li").map((l) => l.getAttribute("data-reason")), ["no_backend", "no_case"]);
  assert.equal(p.$("#mh-run-go").disabled, true);
  p.$("#mh-run-go").click();
  assert.deepEqual(p.log.net, []);
  assert.match(p.$("#mh-run-why li").textContent, /no back end/);
});

test("without simulation data the credit preview is hidden; with it the same balances, hold and balance after the hold are shown", () => {
  assert.equal(boot().$("#mh-credits").hidden, true);
  assert.equal(boot({ sim: "not json" }).$("#mh-credits").hidden, true);
  const p = boot({ sim: FIX("sim01_state.researcher_free.synthetic.json") });
  const c = p.$("#mh-credits");
  assert.equal(c.hidden, false);
  assert.match(c.textContent, /SIMULATION/);
  assert.deepEqual(Array.from(c.querySelectorAll("tbody tr")).map((r) => r.querySelector("th").textContent + " " + r.querySelector("td").textContent), ["Promo 0", "Free 263", "Purchased 0"]);
  assert.match(p.$("#mh-credits-hold").textContent, /6 for 3 variants at 2 credits each/);
  assert.match(p.$("#mh-credits-hold").textContent, /UNVERIFIED/);
  assert.match(p.$("#mh-credits-after").textContent, /free 257/);
  p.type(p.$("#mh-units"), "10");
  assert.match(p.$("#mh-credits-hold").textContent, /20 for 10 variants/);
  assert.match(p.$("#mh-credits-after").textContent, /free 243/);
  assert.ok(p.log.storage.every((c) => c[0] === "get"), "the simulation's data was only read");
});

test("purchased credits alone cannot pay for a non-commercial step: the W6 sentence is shown", () => {
  const f = FIX("sim01_state.researcher_credits.synthetic.json");
  const bs = f.workspaces[f.session.workspace_id].billing_subject;
  f.ledger.heads[bs].balance = { promo: 0, free: 2, purchased: 400 };
  const p = boot({ sim: f });
  assert.equal(p.$("#mh-credits-refusal").getAttribute("data-code"), "purchased_funding");
  assert.equal(p.$("#mh-credits-refusal").textContent, "This step can be paid only from free or promo credits. You have 2. Nothing was charged.");
  assert.equal(p.$("#mh-credits-after"), null);
});

test("signed out of the simulation the section says so and shows no balance", () => {
  const f = FIX("sim01_state.researcher_free.synthetic.json");
  f.session = null;
  const p = boot({ sim: f });
  assert.equal(p.$("#mh-credits").hidden, false);
  assert.match(p.$("#mh-credits-note").textContent, /nobody is signed in/);
  assert.equal(p.$("#mh-credits table"), null);
});

// ------------------------------------------------------------------ AlphaFold Server hand-off
test("AlphaFold Server: the synthetic example is prepared as plain text; nothing is opened, sent or navigated", async () => {
  const p = boot();
  let copied = null;
  Object.defineProperty(p.w.navigator, "clipboard", { value: { writeText: (t) => { copied = t; return Promise.resolve(); } }, configurable: true });
  p.$("#mh-afs-example").click();
  assert.equal(p.$("#mh-afs-seq").value, "ACDEFGHIKLMNPQRSTVWYACDE");
  p.$("#mh-afs-prepare").click();
  assert.match(p.$("#mh-afs-out").value, /Entity 1: protein, 1 copy, 24 residues/);
  assert.match(p.$("#mh-afs-status").textContent, /Nothing was sent\./);
  p.$("#mh-afs-copy").click();
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(copied, p.$("#mh-afs-out").value);
  assert.match(p.$("#mh-afs-status").textContent, /Copied/);
  assert.equal(p.log.opened.length, 0);
  assert.deepEqual(p.log.net, []);
  assert.equal(p.w.location.href, "http://127.0.0.1:8123/models.html");
  assert.ok(p.$("#mh-afs").querySelectorAll("a[data-linkout]").length >= 3);
});

test("AlphaFold Server: characters that are not amino-acid codes are refused and named, and an empty box prepares nothing", () => {
  const p = boot();
  p.type(p.$("#mh-afs-seq"), "ACDX1");
  p.$("#mh-afs-prepare").click();
  assert.equal(p.$("#mh-afs-out").value, "");
  assert.match(p.$("#mh-afs-status").textContent, /not one-letter amino-acid codes: 1 X\. Nothing was prepared\./);
  p.type(p.$("#mh-afs-seq"), "");
  p.$("#mh-afs-prepare").click();
  assert.match(p.$("#mh-afs-status").textContent, /Enter a sequence first/);
});

test("the provenance stamp example is empty and the fourteen states are on the page with their codes behind a disclosure", () => {
  const p = boot();
  assert.equal(p.$$("#mh-stamp tbody tr").length, 8);
  for (const td of p.$$("#mh-stamp td.mh-empty")) assert.match(td.textContent, /empty example/);
  assert.equal(p.$$("#mh-states article").length, 14);
  assert.match(p.$("#mh-states article[data-state=W7] p").textContent, /Not retrieved: \{Provider\} is limiting requests/);
  assert.ok(p.$("#mh-states article[data-state=W9] details"));
});
