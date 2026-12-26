// Tests of the evidence drawer and method card preview (web/si1_evidence.html, web/js/si1_evidence.js; IMP100, task SI1-T09; screens SC12 and SC13).
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_evidence_check.mjs      Every case is SYNTHETIC, not a real person.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import fs from "node:fs";
import vm from "node:vm";
import { JSDOM, root, bootPage, canaryTour } from "./si1_harness.mjs";

const require = createRequire(import.meta.url);
const Core = require(path.join(root, "web", "js", "si1_core.js"));
globalThis.GenoarchSi1Core = Core;
const Ev = require(path.join(root, "web", "js", "si1_evidence.js"));
const SRC = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "si1_evidence.synthetic.json"), "utf8"));
const X = SRC.extra;
const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});
const N = (o) => ({ name: "n", value: "1", label: "computed", prov: "pin:3", ...o });
const IDS = ["pin:3", "ledger:S01"];
const WORDS = X.label_words;

test("a number is shown only with a value, a known label and a provenance id that resolves", () => {
  const r = Ev.resolveNumber(N({}), IDS, WORDS);
  assert.deepEqual([r.shown, r.value, r.label, r.prov], [true, "1", WORDS.computed, "pin:3"]);
  for (const bad of [{ prov: null }, { prov: "" }, { prov: "pin:9" }, { prov: "nope:3" }, { prov: "pin:3 " }, { value: null }, { value: "" }, { label: "unlabelled" }, { label: undefined }]) {
    const x = Ev.resolveNumber(N(bad), IDS, WORDS);
    assert.deepEqual([x.shown, x.value, x.label], [false, "not shown", "withheld"], JSON.stringify(bad));
  }
  assert.equal(Ev.resolveNumber(N({ prov: "pin:9" }), IDS, WORDS).prov, "no provenance id");
  assert.equal(Ev.resolveNumber(N({ prov: "pin:3" }), [], WORDS).shown, false);  // the same number, its id gone from the list
});

test("a missing or unknown label never falls back to calibrated (SI1 section 5 item 1, UX01 F33)", () => {
  for (const label of [undefined, null, "", "calibrate", "Calibrated", "__proto__", "constructor", "toString"]) {
    const r = Ev.resolveNumber(N({ label }), IDS, WORDS);
    assert.equal(r.shown, false, String(label));
    assert.ok(!/calibrated/i.test(r.label + r.value), String(label));
  }
  assert.equal(Ev.resolveNumber(N({ label: "calibrated" }), IDS, WORDS).label, "model confidence, fitted on solved cases; over-confident with the case's own paper withheld");
});

test("term counts are computed from the lists, and an unflagged term counts as not matched", () => {
  const c = Ev.termCounts(X.terms);
  assert.deepEqual([c.n, c.m, c.k, c.absent], [5, 3, 2, 1]);
  assert.equal(c.n, c.m + c.k);
  assert.equal(c.matched, "HP:0000001 (example label A); HP:0000002 (example label B); HP:0000003 (example label C)");
  const d = Ev.termCounts({ present: [{ id: "HP:1", label: "x" }, { id: "HP:2", label: "y", matched: true }], absent_count: 0 });
  assert.deepEqual([d.m, d.k], [1, 1]);
  assert.equal(Ev.fill("{a} and {a} and {b}", { a: 1, b: 2 }), "1 and 1 and 2");
});

test("the data: every number but the example row has a provenance id in the list, ids are well formed and keys are unique", () => {
  const rows = Ev.resolveNumbers(X.numbers, X.provenance_ids, X.label_words, X);
  assert.deepEqual(rows.map((r) => r.shown), [true, true, true, true, true, false]);
  assert.ok(X.provenance_ids.every((i) => Ev.PROV_RX.test(i)));
  assert.equal(new Set(X.numbers.map((n) => n.key)).size, X.numbers.length);
});

maybe("the page opens with the drawer open; its numbers table shows the withheld row as not shown, with the reason", async () => {
  const { doc, result, log, close } = await bootPage("evidence");
  assert.equal(result.ok, true, JSON.stringify(result.errors));
  assert.equal(doc.querySelector("h1").textContent, "Evidence drawer and method card");
  const drawer = doc.getElementById("s1-drawer");
  assert.equal(drawer.hidden, false);
  assert.equal(doc.getElementById("s1-evidence-toggle").getAttribute("aria-expanded"), "true");
  const rows = [...doc.querySelectorAll("#s1-tbl-numbers tbody tr")];
  assert.equal(rows.length, 6);
  const cells = (r) => [...r.children].map((c) => c.textContent);
  assert.deepEqual(cells(rows[0]), ["Confidence in the top-ranked disease", "0.91", "model confidence, fitted on solved cases; over-confident with the case's own paper withheld", "prov_event:1842"]);
  assert.deepEqual(cells(rows[5]), ["Disease annotation frequency (example row)", "not shown", "withheld", "no provenance id"]);
  assert.equal(rows[5].getAttribute("data-shown"), "false");
  assert.equal(doc.getElementById("s1-withheld-reason").textContent, "No resolvable provenance. Every number must trace to a dated source.");
  assert.equal(doc.querySelector('[data-message="SI1-M071"]').textContent.startsWith("Dossier not assembled: a number has no resolvable provenance at "), true);
  const terms = [...doc.querySelectorAll("#s1-slot-terms dd")].map((d) => d.textContent);
  assert.equal(terms[0], "5. Matched to this disease: 3. Not matched: 2 (listed below).");
  assert.equal(terms[3], "1. Weight in the ranking: none. The fitted weight is 0, so absent terms do not change the order.");
  assert.deepEqual([log.net, log.storage, log.console, log.opened, log.timers], [[], [], [], [], []]);
  close();
});

maybe("focus rules of the drawer: opening focuses its heading; Close and Escape shut it and return focus to the Evidence button", async () => {
  const { w, doc, close } = await bootPage("evidence");
  const toggle = doc.getElementById("s1-evidence-toggle"), drawer = doc.getElementById("s1-drawer");
  const esc = () => doc.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  doc.getElementById("s1-evidence-close").click();
  assert.equal(drawer.hidden, true);
  assert.equal(doc.activeElement, toggle);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  esc();  // closed already: nothing moves
  assert.equal(drawer.hidden, true);
  toggle.click();
  assert.equal(drawer.hidden, false);
  assert.equal(doc.activeElement.id, "s1-drawer-h");
  assert.equal(doc.activeElement.textContent, "Evidence: Step 1, DISEASE_A");
  esc();
  assert.equal(drawer.hidden, true);
  assert.equal(doc.activeElement, toggle);
  doc.dispatchEvent(new w.KeyboardEvent("keydown", { key: "a", bubbles: true }));
  toggle.click();
  doc.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  assert.equal(drawer.hidden, false);  // only Escape closes it
  close();
});

maybe("removing a provenance id from the page's list hides the number it backed (the rule follows the data)", async () => {
  const first = await bootPage("evidence");
  const data = JSON.parse(JSON.stringify(first.w.GenoarchSi1Data.evidence));
  first.close();
  data.extra.provenance_ids = data.extra.provenance_ids.filter((i) => i !== "pin:3");
  const { doc, close } = await bootPage("evidence", { data });
  const row = doc.getElementById("s1-number-gap");
  assert.equal(row.getAttribute("data-shown"), "false");
  assert.equal(row.children[1].textContent, "not shown");
  assert.equal(doc.getElementById("s1-number-confidence").getAttribute("data-shown"), "true");
  close();
});

maybe("method card: the fields in order, the headline figure beside its strict partner, Not run in words, the fixed phrase and the AI-use line", async () => {
  const { doc, close } = await bootPage("evidence");
  const sec = doc.getElementById("s1-sec-method");
  assert.equal(sec.querySelector("h2").textContent, "Method and validation: Step 1, disease and gene ranking");
  assert.deepEqual([...sec.querySelectorAll("dl.s1-kv > dt")].map((d) => d.textContent).slice(0, 6), ["Intended use", "Intended users", "Not intended for", "Inputs", "Output", "Validation"]);
  const rows = [...doc.querySelectorAll("#s1-tbl-criteria tbody tr")];
  assert.equal(rows.length, 2);
  const first = rows[0].children[3].textContent;
  for (const needle of ["61 of 100", "23 of 100", "0.232", "0.175 to 0.284", "gene 0.305", "0.244 to 0.360", "strict leave-publication-out, E0b, provisional"]) assert.ok(first.includes(needle), needle);
  assert.equal(rows[0].children[1].textContent, "0.613");
  assert.equal(rows[1].children[1].textContent, "not measured on this release");
  assert.equal(rows[1].children[1].querySelector("[data-message]").getAttribute("data-message"), "SI1-M164");
  assert.equal(rows[1].children[2].textContent, "Not run");
  assert.equal(sec.querySelector('[data-message="SI1-M149"]').textContent, "latest-release, 79.5% own-source overlap");
  assert.ok(sec.textContent.includes("written with assistance from an AI model under the direction of the project owner"));
  assert.ok(sec.textContent.includes("Researchers who can judge a ranked hypothesis. Not patients or the public."));
  assert.ok(!/the diagnosis is|0\.658|0\.146/.test(doc.body.textContent));  // no headline gene figure alone, no figure that E0b did not measure
  close();
});

maybe("canary and structure: nothing leaves the page; tables have captions and row headers; the skip link is first", async () => {
  const { w, doc, log, close } = await bootPage("evidence");
  assert.deepEqual(canaryTour(w, doc, log), []);
  for (const t of doc.querySelectorAll("table")) { assert.ok(t.querySelector("caption"), t.id); assert.ok(t.querySelector("tbody th[scope=row]"), t.id); }
  assert.equal(doc.querySelector("a[href], button").getAttribute("href"), "#s1-main");
  close();
});

maybe("auto start-up and missing data", async () => {
  const a = await bootPage("evidence", { auto: true });
  assert.equal(a.doc.querySelector("h1").textContent, "Evidence drawer and method card");
  assert.ok(a.doc.getElementById("s1-evidence-toggle"));
  a.close();
  const b = await bootPage("evidence", { auto: true, noData: true });
  assert.equal(b.doc.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
  b.close();
});

// SCOPE03-001 (P2): the figure 1,856 of 1,915 was measured with the case's own paper in the index. Wherever the screen prints it (the numbers row, the sentence and its note), the overlap label stands with it,
// and the sentence carries the strict leave-publication-out pair (the README row Disease top-1, strict column, and the README sentence that starts At the reported temperature: disease top-1 0.232,
// 0.175 to 0.284, mean top-1 confidence 0.318). Both the source JSON and the generated page data are read. VER33D-002 (further down) reads the numbers from web/data/strict_evaluation.json and the README.
const OVERLAP = "with the case's own paper in the index (inflated by source-publication overlap)";
function pageData() {
  const ctx = vm.createContext({});
  vm.runInContext(fs.readFileSync(path.join(root, "web", "js", "si1_evidence_data.js"), "utf8"), ctx);
  return ctx.GenoarchSi1Data.evidence;
}
function textsWith(node, needle, out = []) {
  if (Array.isArray(node)) node.forEach((x) => textsWith(x, needle, out));
  else if (node && typeof node === "object") {
    if (typeof node.text === "string" && node.text.includes(needle)) out.push(node.text);
    Object.values(node).forEach((x) => textsWith(x, needle, out));
  }
  return out;
}

test("the 1,856 of 1,915 figure always carries its overlap label, and the sentence the strict pair beside it (SCOPE03-001)", () => {
  for (const [which, data] of [["source json", SRC], ["page data", pageData()]]) {
    const rate = data.extra.numbers.find((n) => n.key === "rate");
    assert.equal(rate.value, "1,856 of 1,915", which);
    assert.ok(rate.name.toLowerCase().includes(OVERLAP), which + ": numbers row name");
    const texts = textsWith(data.sections, "1,856");
    assert.equal(texts.length, 2, which + ": the sentence and its note are the only prose places of the figure");
    for (const t of texts) assert.ok(t.toLowerCase().includes(OVERLAP), which + ": " + t.slice(0, 60));
    const sentence = texts.find((t) => t.includes("1,915 past test cases"));
    assert.ok(sentence, which + ": the sentence");
    for (const needle of ["strict leave-publication-out, provisional", "disease top-1 is 0.232 (95% CI 0.175 to 0.284)", "mean top-1 confidence is 0.318"]) assert.ok(sentence.includes(needle), which + ": " + needle);
    assert.ok(sentence.indexOf("1,856") < sentence.indexOf("0.232"), which + ": the strict pair follows the figure in the same sentence group");
    assert.ok(sentence.includes("For undiagnosed cases the rate is expected to be lower."), which);
  }
});

// VER33D-002 (P3): the strict pair in the sentence is copied text. It is held to the platform's own values (web/data/strict_evaluation.json, default_config: disease_top1 estimate and ci95, mean_top1_confidence
// estimate, each rounded to three decimals) and to the two places of the README that print it, so a refresh of the strict result or a change of the README figure turns this case red until the sentence follows.
test("the strict pair in the evidence sentence equals strict_evaluation.json rounded to three decimals, and the README prints the same (VER33D-002)", () => {
  const strict = JSON.parse(fs.readFileSync(path.join(root, "web", "data", "strict_evaluation.json"), "utf8")).default_config;
  const [top1, low, high, conf] = [strict.disease_top1.estimate, ...strict.disease_top1.ci95, strict.mean_top1_confidence.estimate].map((x) => x.toFixed(3));
  for (const [which, data] of [["source json", SRC], ["page data", pageData()]]) {
    const sentence = textsWith(data.sections, "1,915 past test cases")[0];
    assert.ok(sentence, which + ": the sentence");
    assert.ok(sentence.includes(`disease top-1 is ${top1} (95% CI ${low} to ${high})`), which + ": disease top-1 and its interval");
    assert.ok(sentence.includes(`mean top-1 confidence is ${conf}`), which + ": mean top-1 confidence");
  }
  const readme = fs.readFileSync(path.join(root, "README.md"), "utf8");
  const row = readme.split("\n").find((line) => line.startsWith("| Disease top-1 |"));
  assert.ok(row && row.trimEnd().endsWith(`| ${top1} (${low}-${high}) |`), "README: the Disease top-1 row, strict column: " + row);
  const flat = readme.replace(/\s+/g, " ");
  assert.ok(flat.includes(`At the reported temperature the strict posteriors are over-confident (mean top-1 confidence ${conf} against disease top-1 accuracy ${top1})`), "README: the sentence that starts At the reported temperature");
});

// SCOPE03-012 (P3): the shipped method card (core/genoarch_core/method_card.py, intended_use) says a model confidence, and the strict run shows over-confidence (the README sentence that starts At the reported temperature); this screen
// no longer calls the confidence calibrated, neither in the label word of the numbers table nor in the intended-use line, which is the card's own text.
function cardIntendedUse() {
  const src = fs.readFileSync(path.join(root, "core", "genoarch_core", "method_card.py"), "utf8");
  const m = src.match(/"intended_use":\s*((?:"[^"\n]*"\s*)+),/);
  assert.ok(m, "intended_use not found in method_card.py");
  return [...m[1].matchAll(/"([^"\n]*)"/g)].map((x) => x[1]).join("");
}

test("the confidence is not called calibrated on this screen: the label word and the intended-use line follow the method card (SCOPE03-012)", () => {
  const card = cardIntendedUse();
  assert.ok(card.includes("with a model confidence, the terms that would most change the ranking and gene-association hypotheses."), card);
  for (const [which, data] of [["source json", SRC], ["page data", pageData()]]) {
    const word = data.extra.label_words.calibrated;
    assert.equal(word, "model confidence, fitted on solved cases; over-confident with the case's own paper withheld", which);
    assert.ok(!/calibrated/i.test(word), which);
    assert.deepEqual(textsWith(data.sections, "Research prioritisation"), [card], which + ": intended use equals the method card");
    assert.equal(textsWith(data.sections, "calibrated").length, 0, which + ": no visible section text calls anything calibrated");
    assert.equal(data.extra.numbers[0].key, "confidence", which);
    assert.equal(data.extra.numbers[0].label, "calibrated", which + ": the label key stays an identifier");
  }
});

