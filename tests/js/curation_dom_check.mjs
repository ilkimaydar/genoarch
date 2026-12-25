// DOM tests for the curation workspace view (IMP78), in jsdom. The real web/curation.html is booted with its own script; the network, storage and console are stubs that
// record every use. Run: GENOARCH_JSDOM_PREFIX=<folder that holds node_modules/jsdom> node --test tests/js/curation_dom_check.mjs   (see tests/js/conftest.py for how jsdom is found)
// Everything is SYNTHETIC. Every mutation is made on a copy. Nothing here leaves this process.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const prefix = [process.env.GENOARCH_JSDOM_PREFIX, path.join(root, "tests", "js")].find((p) => p && fs.existsSync(path.join(p, "node_modules", "jsdom", "package.json")));
if (!prefix) { console.log("# SKIP: jsdom not found (set GENOARCH_JSDOM_PREFIX)"); process.exit(0); }
const { JSDOM } = createRequire(path.join(prefix, "x.js"))("jsdom");
globalThis.GenoarchCurationViewNoBoot = true;
const C = createRequire(import.meta.url)(path.join(root, "web", "js", "curation.js"));
delete globalThis.GenoarchCurationViewNoBoot;

// The page without its script tags (they only name files that the test loads itself). They are removed through the DOM, not with a pattern.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "curation.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => node.remove());
  const html = page.serialize();
  page.window.close();
  return html;
})();
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "curation.js"), "utf8");
const DATA = C.EXAMPLE_DATA;
const clone = (x) => JSON.parse(JSON.stringify(x));
const MARKUP = "<img src=x onerror=alert(1)>";

/* Boot the page. opts.auto: use the script's own start-up. opts.data: other data. opts.js: other script text. opts.drop: ids of elements to remove first. */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/curation.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  (opts.drop || []).forEach((id) => w.document.getElementById(id).remove());
  let page = null;
  if (opts.auto) { w.eval(opts.js || MOD_JS); } else {
    w.GenoarchCurationViewNoBoot = true;
    w.eval(opts.js || MOD_JS);
    page = w.GenoarchCurationView.initPage(w.document, opts.data || clone(DATA), {});
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const text = (s) => (typeof s === "string" ? $(s) : s).textContent.replace(/\s+/g, " ").trim();
  const click = (el) => el.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true }));
  const pick = (item, action) => { const r = $("#cw-act-" + item + "-" + action); r.checked = true; r.dispatchEvent(new w.Event("change", { bubbles: true })); };
  const reason = (item, code) => { const s = $("#cw-reason-" + item); s.value = code; s.dispatchEvent(new w.Event("change", { bubbles: true })); };
  const check = (item) => click($('button[data-do="check"][data-item="' + item + '"]'));
  return { dom, w, doc: w.document, log, page, $, $$, text, click, pick, reason, check };
}
const quiet = (p) => { assert.deepEqual(p.log.net, []); assert.deepEqual(p.log.storage, []); assert.deepEqual(p.log.console, []); assert.deepEqual(p.log.opened, []); };
const nothingChosen = (p) => {
  assert.equal(p.$$("input[type=radio]:checked").length, 0, "a radio button is checked");
  assert.deepEqual(p.$$("select").filter((s) => s.id.startsWith("cw-reason-") && s.value !== ""), [], "a reason is chosen");
  assert.deepEqual(p.$$("input[type=number]").filter((n) => n.value !== ""), [], "a number is filled in");
  assert.equal(p.$$("option[selected]").filter((o) => o.value !== "").length, 0);
};

// ------------------------------------------------------------------ the page at start
test("the page boots with one h1, the research-use-only line right under it, the QA caveat and the preview banner", () => {
  const p = boot();
  assert.equal(p.page.ok, true);
  assert.equal(p.$$("h1").length, 1);
  assert.equal(p.text("h1"), "Curation workspace (preview)");
  const ruo = p.$("h1").nextElementSibling;
  assert.equal(ruo.id, "cw-ruo");
  assert.match(ruo.textContent, /^Research use only\./);
  assert.match(ruo.textContent, /research QA, not clinical validation/);
  assert.match(ruo.textContent, /No diagnosis is asserted\.$/);
  assert.match(p.text("#cw-preview"), /SYNTHETIC .* connected to nothing, makes no network request and stores nothing/);
  assert.match(p.text("#cw-preview"), /not saved, not sent/);
  quiet(p);
});

test("nothing is preselected: no action, no reason, no number and no policy or date", () => {
  const p = boot();
  nothingChosen(p);
  assert.equal(p.$("#cw-asof").value, "");
  assert.equal(p.$("#cw-policy").value, "");
  assert.match(p.text("#cw-replay-out"), /Neither is chosen for you/);
});

test("the summary says how many items await review, in the words of SB4 section 5", () => {
  const p = boot();
  assert.equal(p.text("#cw-pending"), "1 evidence items await review and are not counted in this classification.");
  assert.match(p.text("#cw-counts"), /^Items: 5\./);
  assert.match(p.text("#cw-policy-line"), /single .*SB4-D6.*DEFAULT_ASSUMED/);
});

test("the evidence comes first: in every item the evidence precedes what is recorded, which precedes the decision controls", () => {
  const p = boot();
  const items = p.$$("article.cw-item");
  assert.equal(items.length, 5);
  for (const art of items) {
    const kids = Array.from(art.children).map((c) => c.tagName + (c.className ? "." + c.className : ""));
    const evidence = kids.indexOf("H4");
    const facts = kids.indexOf("DL.cw-facts");
    const recorded = Array.from(art.children).findIndex((c) => c.tagName === "H4" && /Recorded/.test(c.textContent));
    const decide = kids.indexOf("FIELDSET.cw-decide");
    assert.ok(evidence > 0 && facts > evidence, art.id);
    assert.ok(recorded > facts, art.id);
    if (decide >= 0) assert.ok(decide > recorded, art.id);
  }
  // the first control in the document comes after the first piece of evidence
  const all = Array.from(p.$("#cw-items").querySelectorAll("*"));
  assert.ok(all.indexOf(p.$("dl.cw-facts")) < all.indexOf(p.$("fieldset.cw-decide")));
});

test("items are listed by id, never by strength, and the page offers no recommended action", () => {
  const p = boot();
  assert.deepEqual(p.$$("article.cw-item").map((a) => a.id), ["cw-item-it1", "cw-item-it2", "cw-item-it3", "cw-item-it4", "cw-item-it5"]);
  const all = p.text("main");
  assert.doesNotMatch(all, /recommend|suggest|best choice|we advise|should accept|should reject|preferred/i);
  assert.equal(p.$$("[data-recommended], [data-default], .cw-recommended").length, 0);
  assert.equal(p.$$("option[selected], input[checked], [aria-checked=true], [aria-selected=true]").filter((n) => n.getAttribute("value") !== "").length, 0);
});

test("each item names its state in words and lists only the actions that the state offers", () => {
  const p = boot();
  const word = (id) => p.text("#cw-item-" + id + "-h .cw-tag[data-state]");
  assert.match(word("it1"), /Accepted and endorsed/);
  assert.match(word("it2"), /Rejected/);
  assert.match(word("it3"), /Stale/);
  assert.match(word("it5"), /^Accepted$/);
  const actions = (id) => p.$$("#cw-item-" + id + " input[type=radio]").map((r) => r.value);
  assert.deepEqual(actions("it1"), ["reject", "withdraw"]);
  assert.deepEqual(actions("it2"), ["accept", "modify", "defer"]);
  assert.deepEqual(actions("it3"), ["accept", "modify", "reject", "withdraw", "defer"]);
  assert.deepEqual(actions("it5"), ["reject", "withdraw", "endorse"]);
  assert.equal(p.$("#cw-item-it4 fieldset"), null);
  assert.match(p.text("#cw-item-it4"), /no draft event, so it is not in the pending lane/);
});

test("the state tags differ by border style or width as well as by their words", () => {
  const p = boot();
  const css = fs.readFileSync(path.join(root, "web", "css", "curation.css"), "utf8");
  const seen = new Map();
  for (const m of css.matchAll(/\.cw-tag\[data-state="(\w+)"\] \{ border: (\d+px) (\w+)/g)) if (m[1] !== "kind") seen.set(m[1], m[2] + " " + m[3]); // "kind" names a producer, not a state
  assert.equal(seen.size, 7);
  assert.equal(new Set(seen.values()).size, seen.size, JSON.stringify([...seen]));
  for (const tag of p.$$(".cw-tag[data-state]")) assert.ok(tag.textContent.trim().length > 0);
});

test("the reason legend lists the closed reason codes and the page has no free-text field", () => {
  const p = boot();
  assert.equal(p.$$("#cw-reasons li").length, 10);
  assert.match(p.text("#cw-reasons"), /SOURCE_CHECKED/);
  assert.equal(p.$$("textarea, input[type=text], input[type=search], [contenteditable]").length, 0);
  assert.equal(p.$$("form").length, 0);
  const sel = p.$("#cw-reason-it2");
  assert.equal(sel.options.length, 11);
  assert.equal(sel.options[0].value, "");
});

test("the history table is a named, keyboard-reachable scroll region, its caption is outside it and the table is named by the caption", () => {
  const p = boot();
  const box = p.$(".cw-scroll");
  assert.equal(box.getAttribute("tabindex"), "0");
  assert.equal(box.getAttribute("role"), "region");
  assert.notEqual(box.getAttribute("aria-label"), p.text("#cw-history-h"));
  const cap = p.$("#cw-hist-cap");
  assert.ok(cap && cap.closest(".cw-scroll") === null);
  assert.equal(p.$("table.cw-table").getAttribute("aria-labelledby"), "cw-hist-cap");
  assert.equal(p.$$("tbody tr").length, DATA.events.length);
  assert.ok(p.$$("thead th[scope=col]").length === 6);
});

// ------------------------------------------------------------------ a draft decision
test("checking a draft with nothing chosen names the problem, records nothing and leaves nothing preselected", () => {
  const p = boot();
  p.check("it2");
  assert.match(p.text("#cw-out-it2"), /1 problem with this draft\. Nothing was recorded\./);
  assert.match(p.text("#cw-out-it2"), /NO_ACTION_CHOSEN/);
  assert.match(p.text("#cw-live"), /has 1 problem\. Nothing was stored\./);
  nothingChosen(p);
  assert.match(p.text("#cw-drafts"), /checked in this tab: 0\./);
  quiet(p);
});

test("a complete draft is shown as a draft that is not stored and not sent, the counts do not change, and nothing leaves the tab", () => {
  const p = boot();
  const before = p.text("#cw-pending") + p.text("#cw-counts") + p.text("#cw-history");
  p.pick("it2", "accept");
  p.reason("it2", "SOURCE_CHECKED");
  p.check("it2");
  const out = p.text("#cw-out-it2");
  assert.match(out, /Draft decision\. Not stored\. Not sent\. Nothing on this page changes\./);
  assert.match(out, /Position the writer expects11/);
  assert.match(out, /Actionaccept/);
  assert.match(out, /Set by the signed-in session when the platform is connected\. This page is not\./);
  assert.match(out, /Research use only\. .*Research QA, not clinical validation\./);
  assert.equal(p.text("#cw-pending") + p.text("#cw-counts") + p.text("#cw-history"), before);
  assert.match(p.text("#cw-drafts"), /checked in this tab: 1\./);
  assert.equal(p.$$("tbody tr").length, DATA.events.length);
  quiet(p);
});

test("a raise of strength is refused with its rule, and a lowered value passes", () => {
  const p = boot();
  p.pick("it2", "modify");
  p.reason("it2", "STRENGTH_LOWERED");
  const num = p.$("#cw-pts-it2");
  num.value = "3";
  p.check("it2");
  assert.match(p.text("#cw-out-it2"), /RAISE_NOT_ALLOWED/);
  num.value = "1";
  p.check("it2");
  assert.match(p.text("#cw-out-it2"), /Draft decision\. Not stored/);
  assert.match(p.text("#cw-out-it2"), /Lowered points1/);
});

test("clearing the choices empties the radio group, the reason, the number and the result", () => {
  const p = boot();
  p.pick("it2", "defer");
  p.check("it2");
  assert.match(p.text("#cw-drafts"), /: 1\./);
  p.click(p.$('button[data-do="clear"][data-item="it2"]'));
  nothingChosen(p);
  assert.equal(p.text("#cw-out-it2"), "");
  assert.match(p.text("#cw-drafts"), /: 0\./);
});

test("a stale item cannot be accepted on the old version; the refusal names the rule", () => {
  const p = boot();
  p.pick("it3", "accept");
  p.reason("it3", "SOURCE_CHECKED");
  p.check("it3");
  assert.match(p.text("#cw-out-it3"), /STALE_BOUND_HASH/);
});

// ------------------------------------------------------------------ replay
test("the replay shows nothing until a date and a policy are chosen, then lists counted and pending items without a total", () => {
  const p = boot();
  p.$("#cw-asof").value = "2026-12-06";
  p.$("#cw-asof").dispatchEvent(new p.w.Event("change", { bubbles: true }));
  assert.match(p.text("#cw-replay-out"), /Choose a date and a policy/);
  p.$("#cw-policy").value = "single";
  p.$("#cw-policy").dispatchEvent(new p.w.Event("change", { bubbles: true }));
  const out = p.text("#cw-replay-out");
  assert.match(out, /As of 2026-12-06T00:00:00Z, policy single\./);
  assert.match(out, /Counted: it1, it3/);
  const listed = p.$$("#cw-replay-out li").map((l) => l.textContent).join(" | ");
  assert.doesNotMatch(listed, /total|tier|classification|VUS|pathogenic|points/i);
  assert.match(out, /No total and no band is shown\./);
  p.$("#cw-policy").value = "two_person";
  p.$("#cw-policy").dispatchEvent(new p.w.Event("change", { bubbles: true }));
  assert.match(p.text("#cw-replay-out"), /Counted: none/);
  assert.match(p.text("#cw-replay-out"), /Accepted, awaiting an endorser: it1, it3/);
  quiet(p);
});

test("a replay with a value that is not a policy shows nothing from it", () => {
  const p = boot();
  p.$("#cw-asof").value = "2026-12-06";
  const sel = p.$("#cw-policy");
  const opt = p.doc.createElement("option");
  opt.value = "three_person"; opt.textContent = "x";
  sel.appendChild(opt);
  sel.value = "three_person";
  sel.dispatchEvent(new p.w.Event("change", { bubbles: true }));
  assert.match(p.text("#cw-replay-out"), /not valid\. Nothing was replayed/);
});

// ------------------------------------------------------------------ escaping, malformed data and fallbacks
test("markup in a key of the data is refused and shown as text only; nothing from the data is drawn", () => {
  const d = clone(DATA);
  d.items[0].payload[MARKUP] = "x";
  const p = boot({ data: d });
  assert.equal(p.page.ok, false);
  assert.equal(p.$$("#cw-items img, #cw-items script, #cw-items b").length, 0);
  assert.equal(p.$$("img").length, 0);
  assert.ok(p.text("#cw-refusal").includes(MARKUP));
  assert.equal(p.$$("article.cw-item").length, 0);
  assert.equal(p.text("#cw-summary"), "");
  assert.equal(p.w.hit, undefined);
  quiet(p);
});

test("markup in a value is refused, and the refusal never repeats the refused text", () => {
  for (const [place, mutate] of [["code", (d) => { d.items[0].payload.code = "<b>MARK</b>"; }], ["variant", (d) => { d.items[1].payload.variant = "<i>MARK</i>"; }],
    ["actor", (d) => { d.events[4].actor = "<script>window.hit=1</script>MARK"; }], ["reason", (d) => { d.events[4].reason_code = "<b>MARK</b>"; }]]) {
    const d = clone(DATA);
    mutate(d);
    const p = boot({ data: d });
    assert.equal(p.page.ok, false, place);
    assert.doesNotMatch(p.text("main"), /MARK/, place);
    assert.equal(p.$$("#cw-items b, #cw-items i, #cw-items script").length, 0, place);
    assert.match(p.text("#cw-live"), /Data not shown\. \d+ problems? found\./);
    assert.equal(p.w.hit, undefined);
  }
});

test("every string the page draws from the data is a text node: no element in the items comes from data markup", () => {
  const p = boot();
  const allowed = new Set(["ARTICLE", "H3", "H4", "SPAN", "DL", "DIV", "DT", "DD", "P", "UL", "LI", "FIELDSET", "LEGEND", "INPUT", "LABEL", "SELECT", "OPTION", "BR", "BUTTON"]);
  for (const el of p.$$("#cw-items *")) assert.ok(allowed.has(el.tagName), el.tagName);
  assert.equal(p.$$("#cw-items a, #cw-items img, #cw-items iframe, #cw-items script, #cw-items style").length, 0);
});

test("when the data are missing the page says so and is not blank (a missing data script left a blank page in the board)", () => {
  const p = boot({ auto: true, js: MOD_JS.replace(/\/\* EXAMPLE_DATA_BEGIN[^*]*\*\/[\s\S]*?\/\* EXAMPLE_DATA_END \*\//, "const EXAMPLE_DATA = null;") });
  assert.match(p.text("#cw-items"), /could not start: its example data are missing\. Nothing is shown\./);
  assert.equal(p.$("#cw-items [role=alert]") !== null, true);
});

test("when drawing throws, a plain message replaces the page and no error text, stack or data is shown", () => {
  const p = boot({ drop: ["cw-summary"] });
  assert.equal(p.page.ok, false);
  assert.match(p.text("#cw-items"), /could not draw these data\. Nothing is shown\. No action was taken\./);
  assert.doesNotMatch(p.text("#cw-items"), /TypeError|null|undefined|at /);
});

test("data written the way the reference package writes it draws the same page", () => {
  const d = clone(DATA);
  d.events.forEach((e, i) => { e.at = e.t; delete e.t; e.prev_hash = i === 0 ? "0".repeat(64) : d.events[i - 1].hash; e.hash = String(i + 1).padStart(2, "0").repeat(32); });
  d.items.forEach((it) => { it.payload.citation_ref = it.payload.citation_key; delete it.payload.citation_key; });
  const q = boot({ data: d });
  const a = boot();
  assert.equal(q.page.ok, true);
  assert.equal(q.text("#cw-items"), a.text("#cw-items"));
});

// ------------------------------------------------------------------ keyboard, headings, auto start
test("every control is a native control in the tab order, every button is type=button and there is no form", () => {
  const p = boot();
  for (const b of p.$$("button")) assert.equal(b.getAttribute("type"), "button");
  for (const el of p.$$("button, input, select")) assert.ok(el.tabIndex >= 0, el.id || el.tagName);
  for (const el of p.$$("input, select")) assert.ok(p.$('label[for="' + el.id + '"]'), "label for " + el.id);
  assert.equal(p.$$("form").length, 0);
  assert.equal(p.$$("[onclick], [onchange], [onerror], [style]").length, 0);
});

test("heading levels do not skip and every id is unique", () => {
  const p = boot();
  let last = 0;
  for (const h of p.$$("h1, h2, h3, h4")) { const n = Number(h.tagName[1]); assert.ok(n <= last + 1, h.textContent); last = n; }
  const ids = p.$$("[id]").map((e) => e.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("the script's own start-up draws the page without any call from the test", () => {
  const p = boot({ auto: true });
  assert.equal(p.$$("article.cw-item").length, 5);
  nothingChosen(p);
  quiet(p);
});
