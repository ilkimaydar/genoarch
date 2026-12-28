// DOM tests for the limits and unknowns view (IMP78), in jsdom. The real web/limits.html is booted with its own script; the network, storage and console are stubs that
// record every use. Run: GENOARCH_JSDOM_PREFIX=<folder that holds node_modules/jsdom> node --test tests/js/limits_dom_check.mjs   (see tests/js/conftest.py for how jsdom is found)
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
const L = createRequire(import.meta.url)(path.join(root, "web", "js", "limits.js"));

// The page without its script tags (they only name files that the test loads itself). They are removed through the DOM, not with a pattern.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "limits.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => node.remove());
  const html = page.serialize();
  page.window.close();
  return html;
})();
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "limits.js"), "utf8");
const INPUT = L.EXAMPLE_INPUT;
const clone = (x) => JSON.parse(JSON.stringify(x));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const MARKUP = "<img src=x onerror=alert(1)> <b>bold</b> &amp; <script>window.hit=1</script> <a href=\"https://example.invalid/x\">link</a>";

/* Boot the page. opts.auto: use the script's own start-up. opts.unmappedCode: the SX3-D7 rule. */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/limits.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  let page = null;
  if (opts.auto) { w.eval(MOD_JS); } else {
    w.GenoarchLimitsViewNoBoot = true;
    w.eval(MOD_JS);
    page = w.GenoarchLimitsView.initPage(w.document, { win: w, unmappedCode: opts.unmappedCode });
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const text = (s) => (typeof s === "string" ? $(s) : s).textContent.replace(/\s+/g, " ").trim();
  async function openFile(content, name = "output.json", size) {
    const input = $("#lv-file");
    const file = new w.File([content], name, { type: "application/json" });
    if (size !== undefined) Object.defineProperty(file, "size", { value: size });
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    input.dispatchEvent(new w.Event("change", { bubbles: true }));
    for (let i = 0; i < 60; i++) { if (!/Reading the file/.test(text("#lv-open-status")) && /a file you opened/.test(text("#lv-source"))) break; await sleep(10); }
  }
  const click = (id) => $(id).dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true }));
  return { dom, w, doc: w.document, log, page, $, $$, text, openFile, click };
}
const quiet = (p) => { assert.deepEqual(p.log.net, []); assert.deepEqual(p.log.storage, []); assert.deepEqual(p.log.console, []); assert.deepEqual(p.log.opened, []); };

// ------------------------------------------------------------------ the page at start
test("the page boots with one h1, the research-use-only line right under it, the preview banner, the audience line and the complete example", () => {
  const p = boot();
  assert.equal(p.page.ok, true);
  assert.equal(p.$$("h1").length, 1);
  assert.equal(p.text("h1"), "Limits and unknowns view (preview)");
  const ruo = p.$("h1").nextElementSibling;
  assert.equal(ruo.id, "lv-ruo");
  assert.match(ruo.textContent, /^Research use only\./);
  assert.match(ruo.textContent, /No diagnosis is asserted\.$/);
  assert.match(p.text("#lv-preview"), /SYNTHETIC example .* connected to nothing, makes no network request and stores nothing/);
  assert.match(p.text("#lv-audience"), /^Audience: research staff and advocates\./);
  assert.match(p.text("footer"), /Research use only\. Not a medical device\. Not for diagnosis\./);
  assert.equal(p.$("#lv-ex-complete").getAttribute("aria-pressed"), "true");
  assert.equal(p.$("#lv-ex-nocard").getAttribute("aria-pressed"), "false");
  assert.equal(p.$$("#lv-body .lv-section").length, 6);
  assert.equal(p.$("#lv-draft"), null, "the complete example is not a draft");
  quiet(p);
});

test("the six sections show the lines of the view as text, in the fixed order, with the notice as the last block", () => {
  const p = boot();
  const out = L.joinView(INPUT, INPUT.dossier);
  const sections = p.$$("#lv-body .lv-section");
  assert.deepEqual(sections.map((s) => s.querySelector("h2").textContent), out.view.lines.filter((l, i, a) => i === 0 || a[i - 1].sec !== l.sec).map((l) => l.text));
  const shown = p.$$("#lv-body .lv-section").map((s) => Array.from(s.querySelectorAll("h2, p, li")).map((x) => x.textContent)).flat();
  assert.deepEqual(shown, out.view.lines.map((l) => l.text));
  const notice = p.$("#lv-body .lv-notice");
  assert.equal(notice.getAttribute("role"), "note");
  assert.deepEqual(Array.from(notice.querySelectorAll("p")).map((x) => x.textContent), INPUT.ruo_notice.split("\n\n"));
  assert.equal(notice.querySelector("p").textContent, "RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE");
  assert.equal(p.$("#lv-body").lastElementChild.className.includes("lv-groups"), true, "the staff table comes after the page and is left out of print");
  assert.ok(notice.compareDocumentPosition(p.$(".lv-groups")) & 4);
});

test("the checks list says what was checked and what was not, and every state is a word", () => {
  const p = boot();
  const items = p.$$("#lv-checks li");
  assert.ok(items.length >= 8);
  for (const li of items) assert.match(li.querySelector(".lv-tag").textContent, /^(Pass|Note|Fail)$/);
  assert.match(p.text("#lv-checks"), /Reading grade 4\.3 against a limit of 9/);
  assert.match(p.text("#lv-checks"), /510 words against a limit of 600/);
  assert.match(p.text("#lv-checks"), /Not checked here: no counsel review/);
  assert.match(p.text("#lv-checks"), /Unmapped-code rule: fixed_line \(SX3-D7, default \(a\) fixed no-card line; labelled DEFAULT_ASSUMED\)/);
});

test("the groups table lists the six kinds with stage, kind, times, reason class and card state", () => {
  const p = boot();
  const rows = p.$$(".lv-groups tbody tr");
  assert.equal(rows.length, 6);
  assert.deepEqual(rows[1].querySelectorAll("th, td").length, 6);
  assert.equal(rows[1].querySelector("th").textContent, "S06");
  assert.equal(rows[1].querySelectorAll("td")[0].textContent, "TISSUE_NOT_COVERED");
  assert.equal(rows[1].querySelectorAll("td")[1].textContent, "3");
  assert.ok(rows.every((r) => /Has text/.test(r.textContent)));
  // the caption is outside the scroll box (it would be clipped at 320 px inside it); the box is a named, focusable region and the table is named by the caption
  assert.equal(p.$(".lv-groups table caption"), null);
  const cap = p.$("#lv-groups-cap");
  assert.ok(cap && cap.closest(".lv-scroll") === null);
  assert.equal(p.$(".lv-groups table").getAttribute("aria-labelledby"), "lv-groups-cap");
  const box = p.$(".lv-groups .lv-scroll");
  assert.equal(box.getAttribute("tabindex"), "0");
  assert.equal(box.getAttribute("role"), "region");
  assert.notEqual(box.getAttribute("aria-label"), p.text("#lv-groups-h") || "");
  assert.ok(p.$$(".lv-groups th[scope=col]").length === 6);
});

// ------------------------------------------------------------------ the three examples
test("the example with a missing card is a draft: the banner is printed, the release is blocked, the no-card line is on the page, and focus moves to the page", () => {
  const p = boot();
  p.click("#lv-ex-nocard");
  assert.match(p.text("#lv-draft"), /^Draft\. Release is blocked/);
  assert.equal(p.$("#lv-draft").getAttribute("role"), "note");
  assert.ok(p.$("#lv-draft").compareDocumentPosition(p.$("#lv-sec-0")) & 4, "the banner is the first block of the page");
  assert.match(p.text("#lv-article"), /Step S10: no evidence was found\. This limit has no plain-language text yet\./);
  assert.equal(p.$("#lv-ex-nocard").getAttribute("aria-pressed"), "true");
  assert.equal(p.$("#lv-ex-complete").getAttribute("aria-pressed"), "false");
  assert.equal(p.doc.activeElement.id, "lv-article");
  assert.match(p.text("#lv-live"), /draft, release blocked/);
  assert.ok(p.$$(".lv-groups tbody tr").some((r) => /No text yet/.test(r.textContent) && /S10/.test(r.textContent)));
  assert.match(p.text("#lv-source"), /one missing card/);
  quiet(p);
});

test("the refused example builds no page: the reason, the next step and the event are shown, and the refused sentence is not", () => {
  const p = boot();
  p.click("#lv-ex-refused");
  assert.equal(p.$("#lv-article"), null);
  assert.equal(p.text("#lv-abstain h2"), "No page was built");
  assert.equal(p.text(".lv-abstain-detail"), L.TEMPLATES.lint_refused.detail);
  assert.match(p.text("#lv-abstain"), /Next step: A person must fix the template\. Research use only\./);
  assert.match(p.text("#lv-abstain"), /Resolves with: report_template_issue/);
  assert.match(p.text("#lv-abstain"), /rule S17F-LINT, stage S17, ids ruled_out/);
  assert.ok(!/ruled out/i.test(p.text("#lv-body")), "the refused sentence is not shown");
  assert.equal(p.$(".lv-groups"), null);
  assert.equal(p.doc.activeElement.id, "lv-abstain-h");
  assert.match(p.text("#lv-checks"), /No page was built, so no text, hash or grade was checked/);
});

test("DEFAULT_ASSUMED SX3-D7: starting with the other rule, refuse_page, the missing-card example builds no page at all", () => {
  const p = boot({ unmappedCode: "refuse_page" });
  p.click("#lv-ex-nocard");
  assert.equal(p.$("#lv-draft"), null);
  assert.equal(p.$("#lv-article"), null);
  assert.equal(p.text("#lv-abstain h2"), "No page was built");
  assert.match(p.text(".lv-abstain-detail"), /^2 limits in this analysis have no plain-language text yet\./);
  assert.match(p.text("#lv-checks"), /Unmapped-code rule: refuse_page/);
});

// ------------------------------------------------------------------ every inserted string is escaped
function hostile() {
  const inp = clone(INPUT);
  inp.strings.lv_title = "Title " + MARKUP;
  inp.strings.lv_intro = "Intro " + MARKUP;
  inp.cards[0].plain.headline = "Head " + MARKUP;
  inp.cards[0].plain.what_happened = "Happened " + MARKUP;
  inp.strings.h3 = "Heading " + MARKUP;
  return inp;
}

test("markup in the data is shown as text: no element is created from it, no script runs, and the literal characters are on the page", () => {
  const p = boot();
  const inp = hostile();
  assert.ok(L.validateInput(inp, inp.dossier).ok, "the hostile strings are well-formed data");
  const out = L.joinView(inp, inp.dossier);
  assert.equal(out.status, "ANSWERED", "the markup passes the wording check, so it reaches the drawing code");
  const res = p.page.show(out, "Source: a test.", { input: inp, dossier: inp.dossier }, false);
  assert.equal(res.ok, true);
  const body = p.$("#lv-body");
  assert.equal(body.querySelectorAll("img, script, b, i, iframe, svg, object, embed, form, style, link, a").length, 0, "no element comes from the data");
  assert.equal(p.w.hit, undefined, "no script ran");
  assert.ok(body.textContent.includes("<img src=x onerror=alert(1)>"));
  assert.ok(body.textContent.includes("<b>bold</b>"));
  assert.ok(body.textContent.includes("&amp;"), "the entity is not decoded");
  assert.ok(body.textContent.includes("<script>window.hit=1</script>"));
  assert.ok(body.innerHTML.includes("&lt;img src=x onerror=alert(1)&gt;"));
  assert.ok(!/<img|<script|<b>/.test(body.innerHTML.replace(/&lt;[^&]*&gt;/g, "")), "only escaped forms reach the markup");
  assert.equal(p.$$("#lv-body [onerror], #lv-body [href]").length, 0);
  quiet(p);
});

test("markup in a file the researcher opens is shown as text through the same path, and an output with a changed line is refused with nothing of it shown", async () => {
  const p = boot();
  const inp = hostile();
  await p.openFile(JSON.stringify(L.joinView(inp, inp.dossier)));
  assert.match(p.text("#lv-source"), /^Source: a file you opened \(\d+ bytes\)\. This page cannot tell where its content came from\. Nothing was uploaded or stored\./);
  assert.ok(p.$("#lv-body").textContent.includes("<b>bold</b>"));
  assert.equal(p.$("#lv-body").querySelectorAll("img, script, b, a").length, 0);
  assert.equal(p.$("#lv-ex-complete").getAttribute("aria-pressed"), "false", "no example is shown as pressed once a file is open");
  const tampered = clone(L.joinView(INPUT, INPUT.dossier));
  tampered.view.lines[2].text = "SECRET-MARKER " + MARKUP;
  await p.openFile(JSON.stringify(tampered));
  assert.equal(p.$("#lv-article"), null, "no partial page");
  assert.equal(p.text("#lv-refusal h2"), "Not shown: the output did not pass the checks");
  assert.ok(!p.$("#lv-body").textContent.includes("SECRET-MARKER"));
  assert.ok(!p.$("#lv-body").textContent.includes("<img"));
  assert.equal(p.$$("#lv-body img, #lv-body script, #lv-body b").length, 0);
  assert.match(p.text("#lv-refusal"), /TEXT .*\/view\/text/);
  assert.equal(p.doc.activeElement.id, "lv-refusal-h");
  quiet(p);
});

test("a key name that is markup appears in a problem pointer as text only", async () => {
  const p = boot();
  const out = clone(L.joinView(INPUT, INPUT.dossier));
  out["<img src=x onerror=alert(1)>"] = 1;
  await p.openFile(JSON.stringify(out));
  assert.equal(p.$$("#lv-body img").length, 0);
  assert.ok(p.text("#lv-refusal").includes("<img src=x onerror=alert(1)>"));
});

test("a ledger code that is markup is refused before it can be drawn (the join takes plain tokens only)", () => {
  const inp = clone(INPUT);
  const dossier = clone(INPUT.dossier);
  dossier.ledger[0].code = "<b>x</b>";
  const res = L.validateInput(inp, dossier);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.pointer === "/dossier/ledger/0/code"));
});

// ------------------------------------------------------------------ files: size, shape, audience, nothing partial
test("a file that is too large, is not JSON, or is meant for another audience is refused, and the page then holds only the refusal", async () => {
  const p = boot();
  await p.openFile("{}", "big.json", L.MAX_FILE_BYTES + 1);
  assert.match(p.text("#lv-refusal"), /SIZE .*larger than 2000000 bytes/);
  assert.equal(p.$$("#lv-body .lv-section").length, 0);
  await p.openFile("{not json", "bad.json");
  assert.match(p.text("#lv-refusal"), /JSON .*not valid JSON/);
  const other = clone(L.joinView(INPUT, INPUT.dossier));
  other.view.audience = "family";
  other.output_hash = L.outputHashOf(other);
  await p.openFile(JSON.stringify(other));
  assert.match(p.text("#lv-refusal"), /AUDIENCE/);
  assert.equal(p.$$("#lv-body .lv-section").length, 0);
  quiet(p);
});

test("a valid output file shows the page without the staff table (a file carries no ledger), and the three stored examples open", async () => {
  const p = boot();
  for (const [name, expect] of [["17f_view.synthetic.json", "#lv-article"], ["17f_view_nocard.synthetic.json", "#lv-draft"], ["17f_view_refused.synthetic.json", "#lv-abstain"]]) {
    await p.openFile(fs.readFileSync(path.join(root, "docs", "impl", "IMP78", "examples", name), "utf8"));
    assert.ok(p.$(expect), name);
    assert.equal(p.$(".lv-groups"), null, "no ledger in a file, so no groups table");
  }
});

// ------------------------------------------------------------------ keyboard, structure, announcements
test("every control is a native button or input with a name, in the page's tab order, and no control has a positive tabindex", () => {
  const p = boot();
  for (const b of p.$$("button")) { assert.equal(b.getAttribute("type"), "button"); assert.ok(b.textContent.trim().length > 3); }
  assert.ok(p.$$("[tabindex]").every((e) => Number(e.getAttribute("tabindex")) <= 0));
  assert.ok(p.$("label[for=lv-file]"));
  assert.equal(p.$$("button, input").length, 4);
  assert.equal(p.$("#lv-live").getAttribute("aria-live"), "polite");
  assert.ok(p.$$("[aria-describedby]").every((e) => e.getAttribute("aria-describedby").split(" ").every((id) => p.doc.getElementById(id))));
  assert.ok(p.$$("[aria-labelledby]").every((e) => e.getAttribute("aria-labelledby").split(" ").every((id) => p.doc.getElementById(id))));
});

test("headings go h1, h2 with no level skipped, and the ids on the page are unique after every example", () => {
  const p = boot();
  for (const id of ["#lv-ex-nocard", "#lv-ex-refused", "#lv-ex-complete"]) {
    p.click(id);
    const levels = p.$$("h1, h2, h3").map((h) => Number(h.tagName.slice(1)));
    assert.equal(levels[0], 1);
    for (let i = 1; i < levels.length; i++) assert.ok(levels[i] - levels[i - 1] <= 1, id + " heading levels " + levels.join(","));
    const ids = p.$$("[id]").map((e) => e.id);
    assert.equal(ids.length, new Set(ids).size, id);
  }
});

test("the page script's own start-up draws the complete example when the page loads", () => {
  const p = boot({ auto: true });
  p.w.document.dispatchEvent(new p.w.Event("DOMContentLoaded"));
  assert.equal(p.$$("#lv-body .lv-section").length, 6);
  quiet(p);
});

test("the research-use-only words are on every state of the page: complete, draft, refused and refused file", async () => {
  const p = boot();
  for (const id of ["#lv-ex-complete", "#lv-ex-nocard", "#lv-ex-refused"]) {
    p.click(id);
    assert.match(p.text("#lv-ruo"), /^Research use only\./);
    assert.match(p.text("#lv-printhead"), /^RESEARCH USE ONLY\. Limits and unknowns page for research staff\. Not for clinical use\. Not a medical device\. Not for diagnosis\.$/);
    assert.match(p.text("footer"), /Research use only\. Not a medical device\. Not for diagnosis\./);
  }
  await p.openFile("{}");
  assert.match(p.text("#lv-ruo"), /^Research use only\./);
});

test("no state is told by colour alone: every tag has a word and the three states have their own border style in the stylesheet", () => {
  const css = fs.readFileSync(path.join(root, "web", "css", "limits.css"), "utf8");
  assert.match(css, /data-state="pass"\] \{ border: 1px solid/);
  assert.match(css, /data-state="note"\] \{ border: 1px dashed/);
  assert.match(css, /data-state="fail"\] \{ border: 3px double/);
  const p = boot();
  p.click("#lv-ex-nocard");
  assert.ok(p.$$(".lv-tag").every((t) => t.textContent.trim().length >= 3));
});
