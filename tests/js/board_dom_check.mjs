// DOM tests for the case board preview (IMP35), in jsdom. The real web/board.html is booted with its own scripts; the network, storage, console and clock are stubs
// that record any use. Run: GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom node --test tests/js/board_dom_check.mjs    (see tests/js/conftest.py for how jsdom is found)
// Every case here is SYNTHETIC. Nothing leaves this process.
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

// The page without its script tags (they only name files the test loads itself). They are removed through the DOM, not with a pattern.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "board.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => node.remove());
  const html = page.serialize();
  page.window.close();
  return html;
})();
const DATA_JS = fs.readFileSync(path.join(root, "web", "js", "board_data.js"), "utf8");
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "board.js"), "utf8");
const DATA = JSON.parse(JSON.stringify(createRequire(import.meta.url)(path.join(root, "web", "js", "board_data.js"))));
const PART_ORDER = DATA.part_order;

/* Boot the page. opts: data (a replacement data object), boot ("auto" runs the page's own start-up; default calls initPage). */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/board.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [], timers: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  const setTimeoutReal = w.setTimeout;
  w.setTimeout = (...a) => { log.timers.push("setTimeout"); return setTimeoutReal.apply(w, a); };
  w.setInterval = () => { log.timers.push("setInterval"); return 0; };
  const cookieBefore = w.document.cookie;
  if (opts.data) w.GenoarchBoardData = opts.data; else w.eval(DATA_JS);
  let page = null;
  if (opts.boot === "auto") { w.eval(MOD_JS); } else {
    w.GenoarchBoardNoBoot = true;
    w.eval(MOD_JS);
    page = w.GenoarchBoard.initPage(w.document, w.GenoarchBoardData, { win: w });
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const type = (el, v) => { el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
  const choose = (el, v) => { el.value = v; el.dispatchEvent(new w.Event("change", { bubbles: true })); };
  const click = (el) => el.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true }));
  const visibleRows = () => $$("tr[data-id]").filter((r) => !r.hidden);
  return { dom, w, doc: w.document, log, page, $, $$, type, choose, click, visibleRows, cookieBefore };
}
const sentenceOf = (n, total = 174) => `Showing ${n} of ${total} messages.`;
const captionOf = (p, table) => p.doc.getElementById(table.getAttribute("aria-labelledby"));

// ------------------------------------------------------------------ the page
test("the page boots from its data: one h1, the research-use-only line directly under it, the preview banner, the footer", () => {
  const p = boot();
  assert.equal(p.page.ok, true, JSON.stringify(p.page.errors));
  assert.equal(p.$$("h1").length, 1);
  assert.equal(p.$("h1").textContent, "Case board (preview)");
  assert.equal(p.$("h1").nextElementSibling.id, "bd-ruo");
  assert.equal(p.$("#bd-ruo").textContent, "Research use only. Not a medical device. Not for diagnosis.");
  assert.match(p.$("#bd-preview").textContent, /connected to nothing/);
  assert.match(p.$("#bd-preview").textContent, /SYNTHETIC/);
  assert.match(p.$("footer").textContent, /Research use only\. Not a medical device\. Not for diagnosis\./);
});

test("the page starts by itself in the auto path and builds the same document", () => {
  const p = boot({ boot: "auto" });
  assert.equal(p.$$(".bd-card").length, 8);
  assert.equal(p.$$("tr[data-id]").length, 174);
});

test("the two skip links and the in-page links point at ids that exist, and every id is unique", () => {
  const p = boot();
  const ids = p.$$("[id]").map((e) => e.id);
  assert.equal(new Set(ids).size, ids.length, "duplicate id");
  const skips = p.$$("a.skip").map((a) => a.getAttribute("href"));
  assert.deepEqual(skips, ["#bd-main", "#bd-steps"]);
  for (const a of p.$$("a[href^='#']")) assert.ok(p.$(a.getAttribute("href")), a.getAttribute("href"));
  assert.equal(p.$("#bd-main").getAttribute("tabindex"), "-1");
  assert.equal(p.$("#bd-steps").getAttribute("tabindex"), "-1");
});

test("every aria-labelledby, aria-describedby and label-for points at an element that exists", () => {
  const p = boot();
  for (const attr of ["aria-labelledby", "aria-describedby"]) for (const e of p.$$(`[${attr}]`)) for (const id of e.getAttribute(attr).split(/\s+/)) assert.ok(p.doc.getElementById(id), `${attr}=${id}`);
  for (const l of p.$$("label[for]")) assert.ok(p.doc.getElementById(l.getAttribute("for")), l.getAttribute("for"));
});

test("headings go h1, h2, h3 without a jump, and every card is a region named by its own heading", () => {
  const p = boot();
  let level = 0;
  for (const h of p.$$("h1, h2, h3, h4")) { const n = Number(h.tagName[1]); assert.ok(n <= level + 1, `${h.textContent} jumps from h${level} to h${n}`); level = n; }
  for (const c of p.$$(".bd-card")) {
    const h = p.doc.getElementById(c.getAttribute("aria-labelledby"));
    assert.equal(h.tagName, "H3");
    assert.equal(c.tagName, "SECTION");
  }
});

test("the page makes no request, writes no storage, sets no cookie, opens nothing, logs nothing and starts no timer, through boot and every control", () => {
  const p = boot();
  p.type(p.$("#bd-q"), "licence");
  p.choose(p.$("#bd-status"), "HELD");
  p.click(p.$("#bd-clear"));
  p.$$("button.bd-btn").forEach((b) => p.click(b));
  p.$$("details").forEach((d) => { d.open = true; });
  assert.deepEqual(p.log.net, []);
  assert.deepEqual(p.log.storage, []);
  assert.deepEqual(p.log.console, []);
  assert.deepEqual(p.log.opened, []);
  assert.deepEqual(p.log.timers, []);
  assert.equal(p.doc.cookie, p.cookieBefore);
  assert.equal(p.$$("[style]").length, 0, "no inline style attribute");
  assert.equal(p.$$("script").length, 0);
  assert.equal(p.$$("iframe, img, object, embed, form, link[rel=preload]").length, 0);
});

// ------------------------------------------------------------------ what is not connected
test("the not-connected table has a caption, column headers, a row header per row, and the word Not connected in every state cell", () => {
  const p = boot();
  const t = p.$("#bd-nc table");
  assert.ok(captionOf(p, t).textContent.length > 10);
  assert.deepEqual(Array.from(t.querySelectorAll("thead th")).map((h) => h.getAttribute("scope")), ["col", "col", "col"]);
  const rows = Array.from(t.querySelectorAll("tbody tr"));
  assert.equal(rows.length, DATA.not_connected.length);
  for (const r of rows) { assert.equal(r.querySelector("th").getAttribute("scope"), "row"); assert.equal(r.children[1].textContent, "Not connected"); }
  assert.equal(t.closest(".bd-scroll").getAttribute("tabindex"), "0");
  assert.ok(t.closest(".bd-scroll").getAttribute("aria-label"));
});

test("the case summary lists five fields and each begins Not connected", () => {
  const p = boot();
  const dts = p.$$("#bd-summary dt").map((e) => e.textContent);
  assert.deepEqual(dts, ["Data class and limits", "Knowledge as of", "Run policy", "Credits", "Gate"]);
  for (const dd of p.$$("#bd-summary dd")) assert.match(dd.textContent, /^Not connected\./);
});

test("the roadmap table lists every step with the roadmap's status and says No under Connected to this page", () => {
  const p = boot();
  const rows = p.$$("#bd-roadmap tbody tr");
  assert.equal(rows.length, DATA.steps.length);
  for (const r of rows) assert.equal(r.lastElementChild.textContent, "No");
  assert.match(p.$("#bd-roadmap tr[data-step='1']").textContent, /Built \(ranking only\)/);
  assert.match(p.$("#bd-roadmap tr[data-step='3']").textContent, /Specified/);
});

// ------------------------------------------------------------------ run controls
test("the run buttons are inactive in words, stay focusable, and say what happened when pressed", () => {
  const p = boot();
  for (const id of ["bd-run-all", "bd-run-selected"]) {
    const b = p.$("#" + id);
    assert.equal(b.getAttribute("aria-disabled"), "true");
    assert.equal(b.disabled, false, "focusable, so a keyboard user can read why it does nothing");
    assert.match(b.textContent, /\(not connected\)$/);
    assert.equal(b.getAttribute("aria-describedby"), "bd-inactive-hint");
    p.click(b);
    assert.equal(p.$("#bd-live").textContent, DATA.run_controls.announce);
  }
  assert.match(DATA.run_controls.announce, /Nothing started/);
});

test("pressing an inactive card button changes no card and starts nothing", () => {
  const p = boot();
  const before = p.$$(".bd-card").map((c) => c.dataset.state + "|" + c.querySelector(".bd-state").textContent);
  p.$$(".bd-card button").forEach((b) => p.click(b));
  assert.deepEqual(p.$$(".bd-card").map((c) => c.dataset.state + "|" + c.querySelector(".bd-state").textContent), before);
  assert.equal(p.$("#bd-live").textContent, DATA.run_controls.announce);
});

test("the state legend is a disclosure that holds the eight states with their labels and borders", () => {
  const p = boot();
  const d = p.$("#bd-legend");
  assert.equal(d.tagName, "DETAILS");
  assert.equal(d.querySelector("summary").textContent, "What the state labels mean");
  const rows = Array.from(d.querySelectorAll("tbody tr"));
  assert.deepEqual(rows.map((r) => r.dataset.state), ["not_run", "running", "done", "abstained", "blocked", "failed", "stale", "superseded"]);
  assert.match(rows[0].textContent, /Ready, Waiting, Not needed, Not run, Cancelled/);
});

// ------------------------------------------------------------------ cards
test("there are eight cards, one per state, and the state is the first text after the heading, as a word", () => {
  const p = boot();
  const cards = p.$$(".bd-card");
  assert.equal(cards.length, 8);
  assert.deepEqual(cards.map((c) => c.dataset.state).sort(), ["abstained", "blocked", "done", "failed", "not_run", "running", "stale", "superseded"]);
  for (const c of cards) {
    const head = c.querySelector("header");
    assert.equal(head.children[0].tagName, "H3");
    assert.equal(head.children[1].className, "bd-state");
    assert.match(head.children[1].textContent, /^State: .+/);
    const model = DATA.cards.find((x) => x.id === c.dataset.card);
    assert.equal(head.children[1].textContent, "State: " + model.label);
  }
});

test("each card shows its parts in the fixed order and never reorders them", () => {
  const p = boot();
  for (const c of p.$$(".bd-card")) {
    const seq = [];
    for (const child of Array.from(c.children)) {
      if (child.tagName === "HEADER") continue;
      if (child.dataset.part === "kv") Array.from(child.querySelectorAll("dt")).forEach((dt) => seq.push(dt.dataset.part));
      else seq.push(child.dataset.part);
    }
    const idx = seq.map((n) => PART_ORDER.indexOf(n));
    assert.ok(idx.every((v, i) => v >= 0 && (i === 0 || v > idx[i - 1])), `${c.dataset.card}: ${seq.join(",")}`);
    assert.equal(seq[0], "where");
  }
});

test("a card that has a message says which register message it uses, and lists the synthetic values it filled in", () => {
  const p = boot();
  const c = p.$("#bd-card-C3");
  assert.match(c.textContent, /Register message SI1-M029\. Filled values \(SYNTHETIC\): points_tier, points, lb, target, n\./);
  assert.match(c.textContent, /Register message SI1-M093, word for word\./);
  assert.equal(c.querySelectorAll(".bd-syn").length, 5);
  assert.match(c.querySelector("[data-part=banner]").textContent, /^The evidence reaches the synthetic-tier range \(7 points\)/);
  assert.match(p.$("#bd-card-C5").textContent, /AlphaGenome's terms allow non-commercial research use only\. Add your own AlphaGenome key in Settings to run it under your own terms\. Nothing was charged\./);
  assert.match(p.$("#bd-card-C6").textContent, /Target assessment failed after 3 attempts \(infrastructure\)\. Not charged\. Retry this step only; 4 other steps are kept\./);
  assert.match(p.$("#bd-card-C7").textContent, /waiting for GPU \(first run of the day can take ~60 s\)/);
});

test("no card leaves a template token open and none contains undefined or an object string", () => {
  const p = boot();
  for (const c of p.$$(".bd-card")) { assert.ok(!/\{[A-Za-z_]+\}/.test(c.textContent), c.id); assert.ok(!/undefined|\[object|NaN/.test(c.textContent), c.id); }
});

test("the running card is not marked busy, because nothing is running", () => {
  const p = boot();
  assert.equal(p.$("#bd-card-C7").getAttribute("aria-busy"), null);
  assert.equal(p.$$("[aria-busy='true']").length, 0);
});

test("the declined card has both What this does not mean and What would change it, and the blocked card names its message", () => {
  const p = boot();
  const dts = Array.from(p.$("#bd-card-C3").querySelectorAll("dt")).map((d) => d.textContent);
  assert.ok(dts.includes("What this does not mean") && dts.includes("What would change it"));
  assert.match(p.$("#bd-card-C5").textContent, /Message id: SI1-M137/);
});

test("the older run view has its own heading and the superseded card says it is read only", () => {
  const p = boot();
  assert.equal(p.$("#bd-older-title").tagName, "H2");
  assert.match(p.$("#bd-card-C8").textContent, /This view is read-only/);
  assert.match(p.$("#bd-card-C8 h3").textContent, /older run SYN-RUN-0001/);
});

test("card links go only to pages of this site, as plain anchors", () => {
  const p = boot();
  const links = p.$$(".bd-card a").map((a) => a.getAttribute("href"));
  assert.deepEqual(links.sort(), ["index.html#method", "models.html"]);
});

// ------------------------------------------------------------------ the catalogue
test("every register row is a table row: 174 rows, a row header each, and the exact text in the text cell", () => {
  const p = boot();
  const rows = p.$$("tr[data-id]");
  assert.equal(rows.length, 174);
  rows.forEach((r, i) => {
    const m = DATA.messages[i];
    assert.equal(r.dataset.id, m.id);
    assert.equal(r.querySelector("th").getAttribute("scope"), "row");
    const cell = r.querySelector("td.bd-text");
    if (m.status === "NO_TEXT") assert.equal(cell.textContent, "No exact text in the spec.", m.id);
    else assert.equal(cell.textContent, m.text.split(DATA.glyph_rule.from).join(DATA.glyph_rule.to), m.id);
    assert.equal(r.dataset.status, m.status);
  });
});

test("the outbound-arrow glyph is shown as the word link", () => {
  const p = boot();
  const cell = p.$("tr[data-id='SI1-M155'] td.bd-text").textContent;
  assert.ok(cell.includes("OMIM:154700 link") && !cell.includes("\u2197"));
});

test("a placeholder is shown with its braces, so it is marked in words and not by colour", () => {
  const p = boot();
  const ph = p.$$("tr[data-id='SI1-M138'] .bd-ph").map((e) => e.textContent);
  assert.deepEqual(ph, ["{n}", "{m}", "{date}"]);
});

test("the status legend counts the five statuses and the counts add up to 174", () => {
  const p = boot();
  const dts = p.$$("#bd-status-legend dt").map((e) => e.textContent);
  assert.deepEqual(dts, ["Live in the Step 1 page (3)", "Changed in the Step 1 page (4)", "Specified, not connected (134)", "Held: wording disputed (9)", "No text in the spec (24)"]);
});

test("the status column says in words what is true today for the seven Step 1 rows", () => {
  const p = boot();
  const word = (id) => p.$(`tr[data-id='${id}'] td:nth-child(5) strong`).textContent;
  assert.equal(word("SI1-M006"), "Live in the Step 1 page");
  assert.equal(word("SI1-M004"), "Changed in the Step 1 page");
  assert.equal(word("SI1-M031"), "Held: wording disputed");
  assert.equal(word("SI1-M043"), "No text in the spec");
  assert.equal(word("SI1-M001"), "Specified, not connected");
});

test("filtering by text hides the other rows, updates the count line and keeps hidden rows out of the way", () => {
  const p = boot();
  p.type(p.$("#bd-q"), "licence");
  const expected = DATA.messages.filter((m) => JSON.stringify([m.id, m.code, m.text, m.trigger, m.step, m.audience, m.note, m.spec, m.status_reason]).toLowerCase().includes("licence")).length;
  assert.ok(expected > 3 && expected < 174);
  assert.equal(p.visibleRows().length, expected);
  assert.equal(p.$("#bd-count").textContent, sentenceOf(expected));
  assert.equal(p.$("tr[data-id='SI1-M001']").hidden, true);
});

test("filtering by status shows exactly that status; a status and a word narrow it further", () => {
  const p = boot();
  p.choose(p.$("#bd-status"), "HELD");
  assert.equal(p.visibleRows().length, 9);
  assert.ok(p.visibleRows().every((r) => r.dataset.status === "HELD"));
  assert.equal(p.$("#bd-count").textContent, sentenceOf(9));
  p.type(p.$("#bd-q"), "K19");
  assert.deepEqual(p.visibleRows().map((r) => r.dataset.id), ["SI1-M031", "SI1-M085"]);
});

test("a filter that matches nothing says so, and Clear filters restores every row and returns focus to the search box", () => {
  const p = boot();
  p.type(p.$("#bd-q"), "zzzz-not-there");
  assert.equal(p.visibleRows().length, 0);
  assert.match(p.$("#bd-count").textContent, /^Showing 0 of 174 messages\. Nothing matches/);
  p.click(p.$("#bd-clear"));
  assert.equal(p.visibleRows().length, 174);
  assert.equal(p.$("#bd-count").textContent, sentenceOf(174));
  assert.equal(p.$("#bd-q").value, "");
  assert.equal(p.$("#bd-status").value, "");
  assert.equal(p.doc.activeElement, p.$("#bd-q"));
});

test("the count line is a polite status region and so is the page's live line", () => {
  const p = boot();
  for (const id of ["bd-count", "bd-live"]) { assert.equal(p.$("#" + id).getAttribute("role"), "status"); assert.equal(p.$("#" + id).getAttribute("aria-live"), "polite"); }
  assert.match(p.$("#bd-live").textContent, /^Board loaded\. 8 synthetic cards: 1 Answered, 1 Out of date, 1 Declined to answer, 1 Ready, 1 Not allowed, 1 Error, 1 Running, 1 Replaced by a newer run\. Preview: connected to nothing\. Showing 174 of 174 messages\.$/);
});

test("no two landmarks of one kind share a name: the section of a table and the scroll region inside it are named apart (V17-IMP35-003)", () => {
  const p = boot();
  const nameOf = (e) => (e.getAttribute("aria-labelledby") ? e.getAttribute("aria-labelledby").split(/\s+/).map((id) => p.doc.getElementById(id).textContent).join(" ") : e.getAttribute("aria-label") || "").trim().toLowerCase();
  const keys = p.$$("section[aria-labelledby], [role=region][aria-label], nav[aria-label], [role=search][aria-label]").map((e) => `${e.tagName === "NAV" ? "navigation" : e.getAttribute("role") === "search" ? "search" : "region"}|${nameOf(e)}`);
  assert.ok(keys.length >= 20, `only ${keys.length} landmarks found`);
  assert.deepEqual(keys.filter((k, i) => keys.indexOf(k) !== i), []);
  assert.equal(p.$("#bd-roadmap .bd-scroll").getAttribute("aria-label"), "Steps and roadmap status, table");
});

// V17-IMP35-005: inside the scroll region a caption is as wide as its table (640 px), so on a 320 px screen only its first 288 px can be read without scrolling sideways
test("every table is named by a caption paragraph above its scroll region, not by a caption inside it (V17-IMP35-005)", () => {
  const p = boot();
  const tables = p.$$("table.bd-table");
  assert.equal(tables.length, 4);
  for (const t of tables) {
    assert.equal(t.querySelector("caption"), null);
    const cap = p.doc.getElementById(t.getAttribute("aria-labelledby"));
    assert.ok(cap && cap.tagName === "P" && cap.textContent.length > 10);
    assert.equal(cap.closest(".bd-scroll"), null);
    assert.equal(cap.nextElementSibling, t.closest(".bd-scroll"));
  }
  assert.equal(new Set(tables.map((t) => t.getAttribute("aria-labelledby"))).size, 4);
});

test("the filter controls have visible labels, the table has a caption and column headers, and the scroll region is focusable and named", () => {
  const p = boot();
  assert.equal(p.doc.querySelector("label[for='bd-q']").textContent, "Search the messages");
  assert.equal(p.doc.querySelector("label[for='bd-status']").textContent, "Status today");
  assert.equal(p.$("#bd-q").type, "search");
  const t = p.$(".bd-cat-table");
  assert.ok(captionOf(p, t).textContent.startsWith("Messages of the SI1 register"));
  assert.equal(t.querySelectorAll("thead th[scope='col']").length, 6);
  assert.equal(t.closest(".bd-scroll").getAttribute("role"), "region");
  assert.equal(t.closest(".bd-scroll").getAttribute("tabindex"), "0");
  assert.equal(p.$("[role=search]").getAttribute("aria-label"), "Filter the message catalogue");
});

// ------------------------------------------------------------------ keyboard and names
test("every control has an accessible name and no tab stop has a positive tabindex", () => {
  const p = boot();
  const stops = p.$$("a[href], button, input, select, summary, [tabindex]");
  assert.ok(stops.length > 20);
  for (const e of stops) {
    const ti = e.getAttribute("tabindex");
    assert.ok(ti === null || ti === "0" || ti === "-1", `${e.tagName} tabindex=${ti}`);
    const name = (e.getAttribute("aria-label") || e.textContent || "").trim() || (e.id && p.doc.querySelector(`label[for='${e.id}']`) ? "labelled" : "");
    assert.ok(name.length > 0, `${e.tagName}#${e.id} has no name`);
  }
});

test("no control is a native disabled button, so every control can be reached with the Tab key", () => {
  const p = boot();
  assert.equal(p.$$("button[disabled], input[disabled], select[disabled]").length, 0);
});

test("the document order of the focus stops starts with the two skip links, then the navigation", () => {
  const p = boot();
  const order = p.$$("a[href], button, input, select, summary, [tabindex='0']").slice(0, 4).map((e) => e.getAttribute("href") || e.id);
  assert.deepEqual(order.slice(0, 2), ["#bd-main", "#bd-steps"]);
  assert.equal(order[2], "index.html");
});

test("the navigation marks this page and links only to pages of this site", () => {
  const p = boot();
  assert.equal(p.$$("nav[aria-label='Main'] a[aria-current='page']").map((a) => a.textContent).join(), "Case board");
  for (const a of p.$$("nav[aria-label='Main'] a")) assert.ok(!/^[a-z]+:/i.test(a.getAttribute("href")), a.getAttribute("href"));
});

// ------------------------------------------------------------------ failure of its own data
test("when the embedded data fails its own check the page says so, builds nothing else and never throws", () => {
  const bad = JSON.parse(JSON.stringify(DATA));
  bad.cards[0].state = "glowing";
  const p = boot({ data: bad });
  assert.equal(p.page.ok, false);
  assert.ok(p.page.errors.length >= 1);
  assert.match(p.$("#bd-body").textContent, /could not start: its embedded data failed its own check/);
  assert.equal(p.$$(".bd-card").length, 0);
  assert.deepEqual(p.log.net, []);
});

test("without the data file the auto start builds no card and does not throw", () => {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/board.html", runScripts: "outside-only" });
  dom.window.eval(MOD_JS);
  assert.equal(dom.window.document.querySelectorAll(".bd-card").length, 0);
});

test("when the data script is gone, did not parse or left no data, the auto start says in the main area that the page could not start (V17-IMP35-001)", () => {
  for (const how of ["missing", "null", "syntax error"]) {
    const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/board.html", runScripts: "outside-only" });
    const w = dom.window;
    const logged = [];
    for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => logged.push(a.map(String).join(" "));
    if (how === "null") w.GenoarchBoardData = null;
    if (how === "syntax error") { try { w.eval("window.GenoarchBoardData = {"); } catch (e) { /* the file does not parse, as in a browser: the global is never set */ } }
    w.eval(MOD_JS);
    const body = w.document.getElementById("bd-body");
    const status = body.querySelector(".bd-status");
    assert.ok(status, `${how}: no message in the main area`);
    assert.match(status.textContent, /^This page could not start: its embedded data failed its own check\. Nothing was loaded\. Research use only\.$/, how);
    assert.equal(body.children.length, 1, how);
    assert.equal(w.document.querySelectorAll(".bd-card").length, 0, how);
    assert.deepEqual(logged, [], `${how}: nothing is logged`);
  }
});

test("data whose lookup tables lack what the page looks up in them is refused before anything is drawn, and never throws (V17-IMP35-002)", () => {
  const cuts = [
    ["a status id that messages use", (d) => { d.statuses = d.statuses.filter((s) => s.id !== "HELD"); }],
    ["a part of the card without its label", (d) => { delete d.part_labels.evidence; }],
    ["a state without its labels", (d) => { delete d.states[1].labels; }],
    ["no list of roadmap steps", (d) => { delete d.steps; }],
    ["a message without its step", (d) => { delete d.messages[3].step; }],
    ["no run controls", (d) => { delete d.run_controls; }],
  ];
  for (const [name, cut] of cuts) {
    const bad = JSON.parse(JSON.stringify(DATA));
    cut(bad);
    const p = boot({ data: bad });
    assert.equal(p.page.ok, false, name);
    assert.match(p.$("#bd-body").textContent, /could not start: its embedded data failed its own check/, name);
    assert.equal(p.$$(".bd-card").length, 0, name);
    assert.equal(p.$$("tr[data-id]").length, 0, name);
    assert.equal(p.$("#bd-body").children.length, 1, name);
  }
});
