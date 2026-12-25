// DOM tests for the research findings report viewer (IMP36), in jsdom. The real web/report.html is booted with its own scripts; the network, storage and console are stubs
// that record every use. Run: GENOARCH_JSDOM_PREFIX=/tmp/imp08_jsdom node --test tests/js/report_view_dom_check.mjs   (see tests/js/conftest.py for how jsdom is found)
// The report is the SYNTHETIC example; every mutation is made on a copy. Nothing here leaves this process.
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

// The page without its script tags (they only name files that the test loads itself). They are removed through the DOM, not with a pattern.
const HTML = (() => {
  const page = new JSDOM(fs.readFileSync(path.join(root, "web", "report.html"), "utf8"));
  page.window.document.querySelectorAll("script").forEach((node) => node.remove());
  const html = page.serialize();
  page.window.close();
  return html;
})();
const DATA_JS = fs.readFileSync(path.join(root, "web", "js", "report_data.js"), "utf8");
const MOD_JS = fs.readFileSync(path.join(root, "web", "js", "report_view.js"), "utf8");
const DATA = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "report_example.synthetic.json"), "utf8"));
const clone = (x) => JSON.parse(JSON.stringify(x));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* Boot the page. opts.data: a report object to show instead of the example. opts.auto: use the module's own start-up. */
function boot(opts = {}) {
  const dom = new JSDOM(HTML, { url: "http://127.0.0.1:8123/report.html", runScripts: "outside-only", pretendToBeVisual: true });
  const w = dom.window;
  const log = { net: [], storage: [], console: [], opened: [] };
  for (const name of ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"]) w[name] = function () { log.net.push(name); throw new Error("network is not available"); };
  w.navigator.sendBeacon = () => { log.net.push("sendBeacon"); return false; };
  w.open = (...a) => { log.opened.push(a); return null; };
  for (const m of ["log", "info", "warn", "error", "debug"]) w.console[m] = (...a) => log.console.push(a.map(String).join(" "));
  const stub = { getItem(k) { log.storage.push(["get", k]); return null; }, setItem(k) { log.storage.push(["set", k]); }, removeItem(k) { log.storage.push(["remove", k]); }, clear() { log.storage.push(["clear"]); }, key() { return null; }, length: 0 };
  Object.defineProperty(w, "localStorage", { value: stub, configurable: true });
  Object.defineProperty(w, "sessionStorage", { value: stub, configurable: true });
  w.eval(DATA_JS);
  let page = null;
  if (opts.auto) { w.eval(MOD_JS); } else {
    w.GenoarchReportViewNoBoot = true;
    w.eval(MOD_JS);
    const data = opts.data ? w.JSON.parse(JSON.stringify(opts.data)) : w.GenoarchReportData;
    page = w.GenoarchReportView.initPage(w.document, data, { win: w });
  }
  const $ = (s) => w.document.querySelector(s), $$ = (s) => Array.from(w.document.querySelectorAll(s));
  const text = (s) => (typeof s === "string" ? $(s) : s).textContent.replace(/\s+/g, " ").trim();
  async function openFile(content, name = "report.json") {
    const input = $("#rp-file");
    const file = typeof content === "string" ? new w.File([content], name, { type: "application/json" }) : content;
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    input.dispatchEvent(new w.Event("change", { bubbles: true }));
    for (let i = 0; i < 50; i++) { if (/^Source: a file you opened/.test(text("#rp-source")) && !/Reading the file/.test(text("#rp-open-status"))) break; await sleep(10); }
  }
  return { dom, w, doc: w.document, log, page, $, $$, text, openFile };
}
const bodyText = (p) => p.text("#rp-body");

// ------------------------------------------------------------------ the page
test("the page boots from its data: one h1, the research-use-only line right under it, the preview banner, and the report notice first in the report", () => {
  const p = boot();
  assert.equal(p.page.ok, true);
  assert.equal(p.$$("h1").length, 1);
  assert.equal(p.text("h1"), "Research findings report viewer");
  const ruo = p.$("h1").nextElementSibling;
  assert.equal(ruo.id, "rp-ruo");
  assert.match(ruo.textContent, /^Research use only\./);
  assert.match(p.text("#rp-preview"), /SYNTHETIC example report .* connected to nothing, makes no network request and stores nothing/);
  assert.match(p.text("footer"), /Research use only\. Not a medical device\. Not for diagnosis\./);
  const notice = p.$(".rp-notice");
  assert.equal(notice.getAttribute("role"), "note");
  assert.deepEqual(Array.from(notice.querySelectorAll("p")).map((x) => x.textContent), DATA.header.ruo_notice.split("\n\n"));
  assert.equal(notice.querySelector("p").textContent, "RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE");
  assert.ok(notice.compareDocumentPosition(p.$("#rp-section-1")) & 4, "the notice comes before the first section");
});

test("the module's own start-up draws the page when the document is ready", async () => {
  const p = boot({ auto: true });
  await sleep(30);
  assert.equal(p.$$(".rp-section").length, 8);
  assert.match(p.text("#rp-live"), /^Report shown: case SYNTH-CASE-0001, 8 sections, 9 claims\.$/);
});

test("headings: the eight section titles are the report's layout in order; no results, interpretation or conclusion heading; levels never jump", () => {
  const p = boot();
  const h2 = p.$$("h2").map((e) => e.textContent);
  assert.deepEqual(h2, ["Open a report", "Viewer checks", ...DATA.header.layout]);
  const all = p.$$("h1,h2,h3").map((e) => [Number(e.tagName[1]), e.textContent]);
  for (const [, t] of all) assert.doesNotMatch(t, /\b(results?|interpretation|conclusions?)\b/i, t);
  let last = 0;
  for (const [lvl] of all) { assert.ok(lvl <= last + 1, "heading level jumps to h" + lvl); last = lvl; }
});

test("landmarks and names: every section is named by its heading, every table has a caption, every scroll region is focusable and named, the file field has a label", () => {
  const p = boot();
  for (const s of p.$$("section")) assert.ok(p.doc.getElementById(s.getAttribute("aria-labelledby")), "section without a heading: " + s.className);
  const art = p.$("article");
  assert.match(art.getAttribute("aria-label"), /^Research findings report, case SYNTH-CASE-0001, run SYNTH-RUN-0001$/);
  assert.equal(p.$$("nav").length, 2);
  for (const n of p.$$("nav")) assert.ok(n.getAttribute("aria-label"));
  const tables = p.$$("table");
  assert.ok(tables.length >= 12);
  for (const t of tables) {
    assert.ok(t.querySelector("caption") && t.querySelector("caption").textContent.length > 5);
    for (const th of t.querySelectorAll("th")) assert.ok(["col", "row"].includes(th.getAttribute("scope")));
    const box = t.parentElement;
    assert.deepEqual([box.getAttribute("role"), box.getAttribute("tabindex")], ["region", "0"]);
    assert.ok(box.getAttribute("aria-label"));
  }
  const label = p.$('label[for="rp-file"]');
  assert.ok(label && p.$("#rp-file").type === "file");
  assert.equal(p.$("#rp-reset").textContent, "Show the embedded example again");
  const live = p.$("#rp-live");
  assert.deepEqual([live.getAttribute("role"), live.getAttribute("aria-live"), live.getAttribute("aria-atomic")], ["status", "polite", "true"]);
});

test("ids are unique and every in-page link leads to an element that exists", () => {
  const p = boot();
  const ids = p.$$("[id]").map((e) => e.id);
  assert.equal(new Set(ids).size, ids.length, "duplicate ids");
  const hrefs = p.$$('a[href^="#"]').map((a) => a.getAttribute("href").slice(1));
  assert.ok(hrefs.length >= 15);
  for (const id of hrefs) assert.ok(p.doc.getElementById(id), "missing target " + id);
  for (const a of p.$$("a")) assert.ok(a.getAttribute("href"), "an anchor without an address");
  assert.equal(p.$$("a").filter((a) => /^[a-z]+:/i.test(a.getAttribute("href"))).length, 0, "no link to another host");
});

test("keyboard: no positive tab index, every control can take focus, every scroll region is reachable", () => {
  const p = boot();
  for (const e of p.$$("[tabindex]")) assert.ok(["-1", "0"].includes(e.getAttribute("tabindex")), e.tagName + " tabindex " + e.getAttribute("tabindex"));
  const stops = p.$$('a[href], button, input, [tabindex="0"]');
  assert.ok(stops.length > 40);
  for (const e of stops.slice(0, 60)) { e.focus(); assert.equal(p.doc.activeElement, e, e.tagName + " " + e.className); }
  assert.equal(p.$$("[disabled]").length, 0);
  assert.equal(p.$("a.skip").getAttribute("href"), "#rp-main");
  assert.ok(p.$("#rp-main") && p.$("#rp-report-start"));
});

test("an evidence link that exists in the report moves focus to its row instead of leaving the page; a provenance event is plain text, not a link", () => {
  const p = boot();
  const pinLink = p.$('a.rp-refid[href="#rp-pin-41"]');
  assert.ok(pinLink);
  const ev = new p.w.MouseEvent("click", { bubbles: true, cancelable: true });
  pinLink.dispatchEvent(ev);
  assert.equal(ev.defaultPrevented, true);
  assert.equal(p.doc.activeElement.id, "rp-pin-41");
  const led = p.$('a.rp-refid[href="#rp-ledger-S07"]');
  led.dispatchEvent(new p.w.MouseEvent("click", { bubbles: true, cancelable: true }));
  assert.equal(p.doc.activeElement.id, "rp-ledger-S07");
  const toc = p.$$(".rp-toc a")[3];
  toc.dispatchEvent(new p.w.MouseEvent("click", { bubbles: true, cancelable: true }));
  assert.equal(p.doc.activeElement.id, "rp-sec-4-h");
  const events = p.$$(".rp-refs .rp-refid").filter((e) => /^prov_event:/.test(e.textContent));
  assert.ok(events.length >= 10);
  for (const e of events) { assert.equal(e.tagName, "SPAN"); assert.match(e.parentElement.textContent, /held with the run; not in this file/); }
});

// ------------------------------------------------------------------ what the report says
test("run status: the composed status is a word, the message is the report's, the guarantee is none claimed, and the hypotheses carry their evidence references", () => {
  const p = boot();
  assert.equal(p.text(".rp-statusline .rp-tag"), "Candidate, answer withheld");
  assert.equal(p.text("#claim-verdict"), DATA.verdict.message);
  const rows = p.$$("#rp-section-1 table")[0].querySelectorAll("tbody tr");
  assert.equal(rows.length, 3);
  assert.match(rows[0].textContent, /GENE_A.*SYNTH:0001.*0\.86 probability.*Calibrated, marginal.*prov_event:3001.*prov_event:3002.*plausible.*contradicted/);
  assert.match(rows[1].textContent, /Reported by the source stage; no calibration claimed here/);
  assert.match(p.text("#rp-section-1"), /Composed guarantee\s*None claimed/);
  assert.match(p.text("#rp-section-1"), /Lowered by\s*S07 reports contradicted/);
  assert.match(p.text("#rp-section-1"), /Evidence that could change the status/);
  assert.match(p.text("#rp-section-1"), /gain: 0\.22 as reported/);
  assert.match(p.text("#rp-section-1"), /gain: no estimate given/);
});

test("abstentions and limits: the stage rows and the report's own rows are counted from the data, the ledger of guarantees is printed with 'none claimed'", () => {
  const p = boot();
  const upstream = DATA.abstention_ledger.filter((a) => a.stage !== "S17").length;
  const own = DATA.abstention_ledger.length - upstream;
  const tables = p.$$("#rp-section-2 table");
  assert.equal(tables[0].querySelectorAll("tbody tr").length, upstream);
  assert.equal(tables[1].querySelectorAll("tbody tr").length, own);
  assert.equal(tables[2].querySelectorAll("tbody tr").length, DATA.unverified_register.length);
  assert.equal(tables[3].querySelectorAll("tbody tr").length, DATA.cascade.stage_ledger.length);
  assert.match(p.text("#rp-section-2"), /End-to-end guarantee: none claimed\./);
  assert.match(p.text("#rp-section-2"), /No end-to-end error guarantee is claimed\./);
  assert.match(p.text("#rp-section-2"), /Abstained means the platform declined to answer at its stated error target\. It does not mean that nothing is wrong\./);
  assert.match(p.text("#rp-section-2"), /Secondary findings were not sought/);
});

test("coverage: the gene with no candidate variant keeps its statement and says it is not an exclusion; kinds of change that were not tested are listed as not assessed", () => {
  const p = boot();
  const s = p.text("#rp-section-3");
  assert.match(s, /Absence here is not evidence of absence in the person\./);
  assert.match(s, /GENE_C\s*Assessed, with gaps/);
  assert.match(s, /This is not an exclusion of any variant\./);
  assert.match(s, /GENE_A\s*Coverage unknown/);
  assert.equal(p.$$("#rp-section-3 table")[1].querySelectorAll("tbody tr").length, 5);
  assert.equal((s.match(/Not assessed/g) || []).length, 4);
  assert.match(s, /When no source reports coverage for a gene, its state is coverage unknown\./);
});

test("variants: a name is printed only where it was validated; the unvalidated variant shows coordinates and says why; each variant shows its platform tier with the not-a-classification label", () => {
  const p = boot();
  const boxes = p.$$(".rp-variant");
  assert.equal(boxes.length, 3);
  assert.match(boxes[0].textContent, /NM_SYNTH0001\.1:c\.100G>A/);
  assert.match(boxes[0].textContent, /Name passed the nomenclature check/);
  assert.match(boxes[2].textContent, /Name not printed: no passing validation record/);
  assert.match(boxes[2].textContent, /Coordinates are shown instead\./);
  assert.doesNotMatch(boxes[2].textContent, /NM_SYNTH/);
  for (const b of boxes) assert.match(b.textContent, /Points tier (VUS|LP).*Points tier computed by the platform; not a classification\./);
  assert.match(boxes[0].textContent, /4 points/);
  assert.match(boxes[0].textContent, /Derived by the platform from the cited records/);
});

test("investigator review: live, stale and not reviewed are told apart in words; no decision or class is shown for a review that is not live", () => {
  const p = boot();
  const rows = p.$$("#rp-section-5 table")[0].querySelectorAll("tbody tr");
  assert.equal(rows.length, 3);
  assert.match(rows[0].textContent, /1-1000100-G-A.*Live review.*candidate.*uncertain significance.*evidence reviewed.*Synthetic Reviewer A.*2026-12-22T15:04:00Z.*so-0001/);
  assert.match(rows[1].textContent, /2-2000200-C-T.*Stale review.*None shown.*None shown.*None shown.*None shown/);
  assert.match(rows[2].textContent, /1-1000900-T-C.*Not reviewed.*None shown/);
  assert.doesNotMatch(rows[1].textContent + rows[2].textContent, /uncertain|candidate|segregation/);
  assert.match(p.text("#rp-section-5"), /Investigator review is a research decision recorded by the named person\. It is not a clinical sign-out/);
  assert.match(p.text("#rp-section-5"), /3 candidate variants: 1 reviewed and live, 1 stale, 1 not reviewed\./);
  assert.equal(p.$$("#rp-section-5 table")[1].querySelectorAll("tbody tr").length, 2);
});

test("how to read this report and the data and model versions: the fixed statements are printed in order; pins print their attribution as text with their age as a measured value", () => {
  const p = boot();
  const items = p.$$("#rp-section-6 ol.rp-fixed li").map((li) => li.querySelector("span").textContent);
  assert.deepEqual(items, DATA.header.fixed.map((f) => f.text));
  assert.match(p.text("#rp-section-6"), /wording by this viewer, not part of the report/);
  const pins = p.$$("#rp-section-7 table")[1].querySelectorAll("tbody tr");
  assert.equal(pins.length, 2);
  assert.match(pins[0].textContent, /pin:41.*hpo.*v2026-09-01.*2026-09-01.*113 days.*Derived by the platform.*pin:41.*B.*Human Phenotype Ontology, release v2026-09-01 \(synthetic attribution string\)/);
  assert.equal(pins[0].id, "rp-pin-41");
  assert.match(p.text("#rp-section-7"), /None recorded/);
});

test("provenance: the identity, the content hash with the note that it is not recomputed, the evidence index, and the prepared fragments with no export control", () => {
  const p = boot();
  const s = p.text("#rp-section-8");
  assert.match(s, /Case id\s*SYNTH-CASE-0001/);
  assert.match(s, /Content hash \(recorded, not recomputed here\)\s*sha256:3abcf6e9/);
  assert.equal(p.$$("#rp-section-8 table")[0].querySelectorAll("tbody tr").length, 14);
  assert.match(s, /This viewer exports, sends and saves nothing\./);
  assert.equal(p.$$("#rp-section-8 table")[1].querySelectorAll("tbody tr").length, 3);
  assert.match(s, /UNKNOWN_ACTIONABILITY/);
  assert.match(s, /Progress status: IN_PROGRESS/);
  assert.equal(p.$$("#rp-body button, #rp-body input, #rp-body a[download]").length, 0, "the report area has no control that exports or sends");
});

test("no state rests on colour: every state tag is a word, and the three review states and the coverage states appear as words", () => {
  const p = boot();
  const tags = p.$$("[data-state]");
  assert.ok(tags.length > 15);
  for (const t of tags) assert.ok(t.textContent.trim().length > 2, "a state without a word: " + t.getAttribute("data-state"));
  const words = new Set(tags.map((t) => t.textContent));
  for (const w of ["Live review", "Stale review", "Not reviewed", "Candidate, answer withheld", "Assessed, with gaps", "Coverage unknown", "Not assessed", "Passed", "Note"]) assert.ok(words.has(w), w);
});

test("the print header carries the notice line, the case and the run; the static research-use-only line stays when the report is refused", () => {
  const p = boot();
  assert.match(p.text("#rp-printhead"), /^RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE\. Research findings report, case SYNTH-CASE-0001, run SYNTH-RUN-0001\. Not for clinical use\. Not a medical device\. Not for diagnosis\.$/);
  assert.equal(p.page.show({ header: {} }, "Source: test", false).ok, false);
  assert.match(p.text("#rp-printhead"), /^RESEARCH USE ONLY/);
  assert.match(p.text("#rp-ruo"), /^Research use only\./);
});

// ------------------------------------------------------------------ strings are text, never markup
const MARKUP = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=2</script> & "quotes" </h2><h1>x</h1>';
test("a claim, a gene name, a statement, a pin attribution and a label that contain markup are shown as text", () => {
  const r = clone(DATA);
  r.verdict.message = MARKUP + r.verdict.message;
  r.hypotheses[0].gene_symbol = MARKUP;
  r.coverage.genes[2].statement = MARKUP;
  r.pins[0].attribution = MARKUP;
  r._label = MARKUP;
  r.header.case_id = MARKUP;
  r.abstention_ledger[0].message = MARKUP;
  const p = boot({ data: r });
  assert.equal(p.page.ok, true, JSON.stringify(p.page.errors));
  assert.equal(p.w.__pwned, undefined);
  assert.equal(p.$$("#rp-body img").length, 0);
  assert.equal(p.$$("script").length, 0, "no script element was created from the report");
  assert.equal(p.$$("h1").length, 1, "an h1 inside a string did not become a heading");
  assert.ok(p.text("#claim-verdict").startsWith(MARKUP));
  assert.ok(p.$("#claim-verdict").innerHTML.includes("&lt;img src=x onerror="));
  assert.ok(p.$("#rp-body").textContent.includes("<script>window.__pwned=2</script>"));
  assert.ok(p.$("#rp-pin-41").textContent.includes(MARKUP));
  assert.ok(p.$(".rp-label").textContent.includes(MARKUP));
  assert.ok(p.$("article").getAttribute("aria-label").includes('"quotes"'));
  assert.equal(p.$$("#rp-body *").filter((e) => Array.from(e.attributes).some((a) => /^on/i.test(a.name))).length, 0);
});

test("an address inside a report never becomes a link", () => {
  const r = clone(DATA);
  r.pins[0].attribution = "See https://example.org/path and javascript:alert(1) and <a href='https://example.org'>x</a>";
  const p = boot({ data: r });
  assert.equal(p.page.ok, true);
  assert.equal(p.$$("#rp-body a").filter((a) => !a.getAttribute("href").startsWith("#")).length, 0);
  assert.ok(p.text("#rp-pin-41").includes("https://example.org/path"));
});

// ------------------------------------------------------------------ refusals, empty states, other states
test("a report that fails a check shows a refusal and nothing else from it; the checks list is emptied and the live region says so", () => {
  const r = clone(DATA);
  r.verdict.message = "UNIQUE-MESSAGE-QQ7";
  r.variants[0].investigator_review.free_text = "x";
  const p = boot({ data: r });
  assert.equal(p.page.ok, false);
  const box = p.$(".rp-refusal");
  assert.equal(box.getAttribute("role"), "alert");
  assert.equal(p.text(box.querySelector("h2")), "Report not shown");
  assert.ok(box.querySelectorAll("li").length >= 1);
  assert.match(box.textContent, /FORBIDDEN.*\/variants\/0\/investigator_review\/free_text/);
  assert.equal(p.$("article"), null);
  assert.doesNotMatch(p.$("#rp-body").textContent, /UNIQUE-MESSAGE-QQ7/);
  assert.equal(p.$("#rp-checks").children.length, 0);
  assert.match(p.text("#rp-live"), /^Report not shown\. \d+ problems? found\.$/);
  assert.equal(p.doc.activeElement.id, "rp-refusal-h");
});

test("a refusal lists at most twenty problems and says how many more", () => {
  const r = clone(DATA);
  for (let i = 0; i < 30; i++) r["extra_" + i] = 1;
  const p = boot({ data: r });
  assert.equal(p.$$(".rp-problems li").length, 20);
  assert.match(p.text(".rp-refusal"), /And 10 more\./);
});

test("a report in which a variant needs a second review shows that state in words and no decision", () => {
  const r = clone(DATA);
  const v = r.variants[2];
  v.investigator_review = { state: "needs_second_review", statement: v.investigator_review.statement };
  r.investigator_review_summary = { n_total: 3, n_reviewed: 2, n_stale: 1, n_not_reviewed: 0 };
  const p = boot({ data: r });
  assert.equal(p.page.ok, true, JSON.stringify(p.page.errors));
  assert.match(p.text("#rp-section-5 table tbody tr:nth-child(3)"), /Needs second review.*None shown/);
  assert.match(p.text("#rp-section-4"), /A second reviewer is required and has not recorded a review/);
});

test("an abstained report with empty lists shows 'None recorded in this report' where a list is empty, and never a blank table", () => {
  const r = clone(DATA);
  r.verdict = Object.assign(r.verdict, { status: "abstained", answer_withheld: true, message: "No answer is stated. This is a research-use-only result, not a diagnosis or clinical advice.", downgraded_by: null, supports: [], caveats: [], carry_forward: [], resolving_evidence: [], s08_routing_status: null });
  r.hypotheses = [];
  r.variants = [];
  r.signoff_log = [];
  r.investigator_review_summary = { n_total: 0, n_reviewed: 0, n_stale: 0, n_not_reviewed: 0 };
  r.coverage.genes = [];
  r.unverified_register = [];
  r.methods.stages = [];
  r.methods.author_only_items = [];
  r.pins = [];
  r.exports = { phenopacket_interpretations: [] };
  const p = boot({ data: r });
  assert.equal(p.page.ok, true, JSON.stringify(p.page.errors));
  assert.equal(p.text(".rp-statusline .rp-tag"), "Abstained, answer withheld");
  assert.equal(p.$$("#rp-body table tbody").filter((t) => t.children.length === 0).length, 0);
  const none = p.$$("#rp-body .rp-none").map((e) => e.textContent);
  assert.ok(none.some((t) => /Candidate hypotheses: None recorded in this report\./.test(t)));
  assert.ok(none.some((t) => /Review state by variant: None recorded in this report\./.test(t) || /None recorded in this report\./.test(t)));
  assert.match(p.text("#rp-section-4"), /None recorded in this report\./);
  assert.match(p.text(".rp-statusline"), /The platform states no answer/);
});

// ------------------------------------------------------------------ opening a file
test("opening a valid report file replaces the example, says it came from a file, and echoes neither the file name nor anything to the network or storage", async () => {
  const r = clone(DATA);
  r.header.case_id = "SYNTH-CASE-FILE";
  r.header.run_id = "SYNTH-RUN-FILE";
  const p = boot();
  await p.openFile(JSON.stringify(r), "PATIENT-NAME-QQ7.json");
  assert.match(p.text("#rp-source"), /^Source: a file you opened \(\d+ bytes\)\. This page cannot tell where its content came from\. Nothing was uploaded or stored\.$/);
  assert.match(p.$("article").getAttribute("aria-label"), /SYNTH-CASE-FILE/);
  assert.doesNotMatch(p.doc.body.textContent, /PATIENT-NAME-QQ7/);
  assert.match(p.text("#rp-live"), /Report shown: case SYNTH-CASE-FILE/);
  assert.equal(p.doc.activeElement, p.$("article"));
  assert.match(p.text("#rp-printhead"), /case SYNTH-CASE-FILE, run SYNTH-RUN-FILE/);
  assert.deepEqual([p.log.net, p.log.storage, p.log.console, p.log.opened], [[], [], [], []]);
});

test("opening a file that is not JSON, not a report, too large or unreadable shows a refusal, never the previous report", async () => {
  let p = boot();
  await p.openFile("{this is not json", "a.json");
  assert.match(p.text(".rp-refusal"), /The file is not valid JSON\./);
  assert.equal(p.$("article"), null);
  p = boot();
  await p.openFile(JSON.stringify({ header: {} }), "b.json");
  assert.equal(p.$$(".rp-refusal").length, 1);
  assert.equal(p.$("article"), null);
  p = boot();
  const big = { name: "big.json", size: 2000001 };
  await p.openFile(big);
  assert.match(p.text(".rp-refusal"), /larger than 2000000 bytes/);
  assert.equal(p.$("article"), null);
  assert.deepEqual(p.log.net, []);
});

test("the reset button brings back the embedded example after a refusal", async () => {
  const p = boot();
  await p.openFile("[]", "c.json");
  assert.equal(p.$("article"), null);
  p.$("#rp-reset").dispatchEvent(new p.w.MouseEvent("click", { bubbles: true }));
  assert.ok(p.$("article"));
  assert.equal(p.text("#rp-source"), "Source: the embedded SYNTHETIC example report.");
});

// ------------------------------------------------------------------ what the page may not do
test("after boot and after every interaction above, the page made no request, wrote no storage and printed nothing", async () => {
  const p = boot();
  p.$$(".rp-refs a")[0].dispatchEvent(new p.w.MouseEvent("click", { bubbles: true, cancelable: true }));
  await p.openFile(JSON.stringify(DATA));
  p.$("#rp-reset").dispatchEvent(new p.w.MouseEvent("click", { bubbles: true }));
  assert.deepEqual(p.log, { net: [], storage: [], console: [], opened: [] });
});

test("an independent wording check over the rendered page: no banned word, 'diagnos' only in a sentence that denies it, and none of the scope-sensitive terms", () => {
  const p = boot();
  const all = p.text("#rp-body") + " " + p.text("#rp-checks") + " " + p.text("main");
  for (const rx of [/\bpositive\b/i, /\bnegative\b/i, /ruled out/i, /\bhealthy\b/i, /ai-powered/i, /state of the art/i, /clinical-grade/i, /\breportable\b/i, /\bexcluded\b/i, /\bsigned off\b/i]) {
    assert.doesNotMatch(all, rx, String(rx));
  }
  const sentences = all.split(/(?<=[.!?])\s+/).filter((s) => /diagnos/i.test(s));
  assert.ok(sentences.length >= 4);
  for (const s of sentences) assert.match(s, /\b(?:no|not|never|without)\b/i, "an unnegated mention: " + s);
  const notice = p.text(".rp-notice");
  const SENSITIVE = /\b(?:dose|dosage|dosing|concentration|drug|compound|synthesis|prescri\w+|treatment|therapy|cure)\b/gi;
  assert.deepEqual(all.replaceAll(notice, "").match(SENSITIVE) || [], [], "outside the fixed notice");
  assert.deepEqual(notice.match(SENSITIVE), ["cure", "Drug"], "the fixed notice names a regulator and denies a cure; nothing else");
});
