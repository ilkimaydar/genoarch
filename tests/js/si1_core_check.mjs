// Tests of the shared SI1 screen core (web/js/si1_core.js, IMP100). Pure functions run under Node; the DOM tests need jsdom (GENOARCH_JSDOM_PREFIX) and skip without it.
// Run: GENOARCH_JSDOM_PREFIX=<folder with node_modules/jsdom> node --test tests/js/si1_core_check.mjs      Every case is SYNTHETIC, not a real person.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import { JSDOM, root, read } from "./si1_harness.mjs";

const Core = createRequire(import.meta.url)(path.join(root, "web", "js", "si1_core.js"));
const T = (text, source = "SI1 2") => ({ text, source });
const DENIED = { id: "SI1-M135", code: "DENIED template", text: "{stage} was not run: {code_text}. Nothing was sent or charged. To proceed: {resolves_with}.", status: "SPECIFIED", spec: "F6", step: "F6" };
const VALUES = { stage: "Step 3", code_text: "a person must decide", resolves_with: "a person decides" };

function valid() {
  return {
    schema: "genoarch-si1-screen", schema_version: "1.0", synthetic_notice: "SYNTHETIC, not a real person", screen: "gate", spec_screens: ["SC02"], tasks: ["SI1-T03"],
    page: { title: T("Sign-in"), ruo: T(Core.RUO_LINE, "SI1 wireframe consent_gate"), lede: T("A lede."), case: T("Case SYN-0001.") },
    messages: [JSON.parse(JSON.stringify(DENIED))],
    sections: [{ id: "one", heading: T("One"), blocks: [{ type: "text", text: "Hello.", source: "SI1 2" }, { type: "message", message: "SI1-M135", values: { ...VALUES } }] }]
  };
}
function rich() {
  const d = valid();
  d.sections[0].blocks = [
    { type: "text", text: "Hello.", source: "SI1 2", cls: "note" }, { type: "message", message: "SI1-M135", values: { ...VALUES } },
    { type: "kv", items: [{ label: T("Label"), text: T("Value") }, { label: T("Second"), text: { message: "SI1-M135", values: { ...VALUES } } }] },
    { type: "list", items: [T("one"), T("two")] },
    { type: "table", id: "t", caption: T("A table."), headers: [T("A"), T("B")], rows: [[T("a1"), T("b1")], { id: "r2", cells: [T("a2"), T("b2")], differs: true }] },
    { type: "disclosure", id: "d", summary: T("More"), blocks: [{ type: "text", text: "Inside.", source: "SI1 2" }] },
    { type: "group", id: "g", heading: T("Group"), kind: "rule", blocks: [{ type: "slot", id: "s", label: T("Slot") }] },
    { type: "control", kind: "button", id: "b", label: T("Press") },
    { type: "control", kind: "action", id: "act", label: T("Check") },
    { type: "control", kind: "checkbox", id: "c", label: T("Tick"), hint: T("A hint.") },
    { type: "control", kind: "radio", name: "rg", legend: T("Choose"), options: [{ id: "x", label: T("X"), detail: T("detail"), checked: true }, { id: "y", label: T("Y") }] },
    { type: "control", kind: "text", id: "tx", label: T("Type"), maxlength: 12 },
    { type: "control", kind: "select", id: "se", label: T("Pick"), options: [{ id: "p", label: T("P") }, { id: "q", label: T("Q") }] }
  ];
  return d;
}
const errorsOf = (d) => Core.validateScreen(d).errors;
const bad = (mutate, needle) => { const d = valid(); mutate(d); const e = errorsOf(d); assert.ok(e.some((x) => x.includes(needle)), `expected an error with "${needle}", got ${JSON.stringify(e)}`); };

test("a valid screen and a rich screen pass; the fixed notice constants are the ones the spec and the R13 brief give", () => {
  assert.deepEqual(errorsOf(valid()), []);
  assert.deepEqual(errorsOf(rich()), []);
  assert.equal(Core.RUO_LINE, "Research use only. Not a medical device. Not for diagnosis.");
  assert.equal(Core.SYNTHETIC_NOTICE, "SYNTHETIC, not a real person");
  assert.deepEqual(Core.USABLE, ["LIVE", "SPECIFIED"]);
});

test("every validation rule has a negative test", () => {
  bad((d) => { d.schema = "x"; }, "schema must be");
  bad((d) => { d.schema_version = "2"; }, "schema_version");
  bad((d) => { d.synthetic_notice = "SYNTHETIC"; }, "synthetic_notice");
  bad((d) => { d.screen = "nope"; }, "screen is not one of");
  bad((d) => { d.extra_key = 1; }, "extra key extra_key");
  bad((d) => { d.page.ruo.text = "Research use only."; }, "page.ruo must be");
  bad((d) => { delete d.page.lede; }, "page.lede");
  bad((d) => { d.sections[0].id = "Bad Id"; }, "id must be lower-case");
  bad((d) => { d.sections[0].blocks[0].source = "somewhere"; }, "source is not");
  bad((d) => { d.sections[0].blocks[0].source = "SI1-M135"; }, "source is not");
  bad((d) => { d.sections[0].blocks[0].source = "PREVIEW"; }, "PREVIEW text must be");
  bad((d) => { d.sections[0].blocks[0].text = "The result is positive."; }, "wording rule positive");
  bad((d) => { d.sections[0].blocks[0].extra = 1; }, "extra key extra");
  bad((d) => { d.sections[0].blocks.push({ type: "nope" }); }, "unknown block type");
  bad((d) => { d.sections[0].blocks[1].message = "SI1-M999"; }, "not in the embedded register rows");
  bad((d) => { delete d.sections[0].blocks[1].values.stage; }, "unfilled placeholder");
  bad((d) => { d.sections[0].blocks[1].values.other = "x"; }, "not a placeholder");
  bad((d) => { d.sections[0].blocks[1].values.stage = "a healthy case"; }, "wording rule healthy");
  bad((d) => { d.messages[0].status = "HELD"; }, "must be one of LIVE, SPECIFIED");
  bad((d) => { d.messages[0].status = "NO_TEXT"; }, "must be one of LIVE, SPECIFIED");
  bad((d) => { d.messages[0].text = "A dose of something."; }, "wording rule dose");
  bad((d) => { d.messages.push(JSON.parse(JSON.stringify(DENIED))); }, "duplicate or missing id");
  bad((d) => { d.messages[0].id = "M135"; }, "id is not SI1-Mnnn");
  bad((d) => { d.sections = []; }, "sections missing");
  bad((d) => { d.sections[0].blocks = []; }, "blocks missing or empty");
  bad((d) => { d.extra = { source: "PREVIEW" }; }, "extra: needs a source");
  bad((d) => { d.extra = { source: "SI1 4.4", note: "a healthy case" }; }, "wording rule healthy");
});

test("rule checks on tables, controls and prototype keys", () => {
  const r = rich();
  const t = (f, needle) => { const d = JSON.parse(JSON.stringify(r)); f(d); assert.ok(errorsOf(d).some((x) => x.includes(needle)), needle + " :: " + JSON.stringify(errorsOf(d))); };
  t((d) => { d.sections[0].blocks[4].rows[0].pop(); }, "cells must match the headers");
  t((d) => { d.sections[0].blocks[4].rows[1].extra = 1; }, "extra key extra");
  t((d) => { d.sections[0].blocks[7 + 2].kind = "range"; }, "control kind is not one of");
  t((d) => { delete d.sections[0].blocks[10].name; }, "radio name missing");
  t((d) => { d.sections[0].blocks[10].options = []; }, "options missing");
  t((d) => { d.sections[0].blocks[10].options[1].checked = true; }, "more than one option is declared checked");
  t((d) => { d.sections[0].blocks[10].options[0].checked = false; }, "checked must be true or absent");
  t((d) => { d.sections[0].blocks[12].options[0].id = ""; }, "id missing");
  const d = JSON.parse('{"schema":"genoarch-si1-screen","__proto__":{"x":1}}');
  assert.ok(Core.validateScreen(d).errors.some((x) => x.includes("key __proto__ is not allowed")));
  const e = JSON.parse(JSON.stringify(valid()));
  e.extra = JSON.parse('{"source":"SI1 4.4","rows":[{"__proto__":{"a":1}}]}');
  assert.ok(Core.validateScreen(e).errors.some((x) => x.includes("__proto__")));
  let deep = { type: "text", text: "x", source: "SI1 2" };
  for (let i = 0; i < 6; i++) deep = { type: "group", heading: T("g"), blocks: [deep] };
  const f = valid(); f.sections[0].blocks = [deep];
  assert.ok(errorsOf(f).some((x) => x.includes("nested too deep")));
});

test("source kinds", () => {
  const k = Core.sourceKind;
  assert.equal(k("SI1-M135"), "register");
  assert.equal(k("SI1 4.4"), "spec");
  assert.equal(k("SI1 2"), "spec");
  assert.equal(k("SI1 wireframe asof_control"), "wireframe");
  assert.equal(k("SI1 wireframe nope"), null);
  assert.equal(k("PREVIEW"), "preview");
  for (const s of ["", "SI1 4.4.1", "si1 4.4", "SI1-M13", null, 5, undefined]) assert.equal(k(s), null, String(s));
});

test("the wording lint names each family, lets the two fixed sentences through and is a stand-in", () => {
  const probes = { positive: "a positive result", negative: "a negative finding", "ruled out": "it was ruled out", healthy: "a healthy person", diagnosis: "the diagnosis is", treatment: "a treatment plan", dose: "the dose is", "patient-ready": "patient-ready output", clinical: "clinical use", safe: "it is safe", advice: "we recommend this", cure: "a cure", pathogenic: "a pathogenic variant" };
  assert.deepEqual(Object.keys(probes).sort(), [...Core.LINT_RULES].sort());
  for (const [rule, text] of Object.entries(probes)) assert.ok(Core.lintText(text).includes(rule), rule);
  assert.deepEqual(Core.lintText(Core.RUO_LINE), []);
  assert.deepEqual(Core.lintText("Not intended for clinical diagnosis or treatment decisions"), []);
  assert.deepEqual(Core.lintText("Run steps in order. Nothing was charged."), []);
  assert.deepEqual(Core.lintText("Unknown is allowed and is treated as not permitted."), []);  // ordinary use of the word is not a treatment claim
  assert.ok(Core.lintText("to treat the patient").includes("treatment"));
  assert.ok(Core.lintText("The treatments listed").includes("treatment"));
  // the third fixed sentence is the dossier refusal that denies the words (register row SI1-M073); an altered sentence is still caught
  assert.deepEqual(Core.lintText("This dossier states no efficacy, dosing, eligibility or treatment recommendation."), []);
  assert.ok(Core.lintText("This dossier states a dosing recommendation.").includes("dose"));
  assert.ok(Core.lintText("This dossier states no efficacy, dosing, eligibility or treatment recommendation. The treatment plan follows.").includes("treatment"));
  assert.deepEqual(Core.ALLOWED_SENTENCES.length, 3);
});

test("templates: filled values are marked, unfilled placeholders stay visible, a choice token can be filled", () => {
  const text = "No release of {resource} dated {on or before|before} that day. See {x}.";
  assert.deepEqual(Core.placeholderNames(text), ["resource", "on or before|before", "x"]);
  assert.equal(Core.fillTemplate(text, { resource: "ExampleDB", "on or before|before": "before" }), "No release of ExampleDB dated before that day. See {x}.");
  const segs = Core.fillSegments(text, { resource: "ExampleDB" });
  assert.deepEqual(segs.map((s) => s.t), ["text", "syn", "text", "ph", "text", "ph", "text"]);
  assert.equal(Core.fillTemplate("plain", { a: 1 }), "plain");
  assert.equal(Core.fillTemplate("{a}", { a: "<img onerror=x>" }), "<img onerror=x>");
});

test("walkStrings lists every sourced string in reading order and none of the register rows", () => {
  const strings = Core.walkStrings(rich());
  assert.ok(strings.length > 20);
  assert.ok(strings.every((s) => Core.sourceKind(s.source)));
  assert.equal(strings[0].path.startsWith("page."), true);
  assert.ok(!strings.some((s) => s.text.includes("was not run")));
});

test("core source: no markup sink, no network, no storage, no console, no clock", () => {
  const src = read("web/js/si1_core.js");
  const pieces = ["inner" + "HTML", "outer" + "HTML", "insertAdjacent" + "HTML", "document." + "write", "ev" + "al(", "new Func" + "tion", "Math." + "random", "Date." + "now", "new Da" + "te", "console" + ".",
    "fetch" + "(", "XMLHttp" + "Request", "Web" + "Socket", "Event" + "Source", "send" + "Beacon", "local" + "Storage", "session" + "Storage", "indexed" + "DB", "document." + "cookie", "window." + "open", "location" + ".", "history" + "."];
  for (const p of pieces) assert.ok(!src.includes(p), p);
});

const maybe = JSDOM ? test : (name) => test(name, { skip: "jsdom not found (set GENOARCH_JSDOM_PREFIX)" }, () => {});

function page(data, hooks) {
  const dom = new JSDOM('<main id="s1-main"><div id="s1-body"></div></main><div id="s1-live" role="status"></div>', { runScripts: "outside-only", url: "http://127.0.0.1:8123/x.html" });
  dom.window.GenoarchSi1NoBoot = true;
  dom.window.eval(read("web/js/si1_core.js"));
  const out = dom.window.GenoarchSi1Core.initScreen(dom.window.document, data, hooks);
  return { dom, w: dom.window, doc: dom.window.document, out };
}

maybe("DOM: every block type renders as the spec says (landmarks, row headers, captions, unticked box, inert button)", () => {
  const { doc, out, w } = page(rich());
  assert.equal(out.ok, true);
  assert.equal(doc.querySelectorAll("h1").length, 1);
  assert.equal(doc.getElementById("s1-ruo").textContent, Core.RUO_LINE);
  assert.equal(doc.getElementById("s1-synthetic").textContent, "SYNTHETIC, not a real person");
  assert.equal(doc.getElementById("s1-preview").textContent, Core.PREVIEW.banner);
  const table = doc.getElementById("s1-tbl-t");
  assert.equal(table.querySelector("caption").textContent, "A table.");
  assert.ok([...table.querySelectorAll("tbody tr")].every((tr) => tr.firstElementChild.tagName === "TH" && tr.firstElementChild.getAttribute("scope") === "row"));
  assert.equal(table.closest(".s1-scroll").getAttribute("role"), "region");
  assert.equal(doc.getElementById("s1-row-r2").getAttribute("data-differs"), "true");
  assert.equal(doc.getElementById("s1-c").checked, false);
  assert.equal(doc.querySelectorAll("input[name=rg]").length, 2);
  assert.deepEqual([doc.getElementById("s1-rg-x").checked, doc.getElementById("s1-rg-y").checked], [true, false]);  // only a declared default is checked
  assert.ok(doc.querySelector("fieldset#s1-rg legend"));
  assert.equal(doc.getElementById("s1-tx").getAttribute("maxlength"), "12");
  assert.equal(doc.getElementById("s1-tx").getAttribute("autocomplete"), "off");
  const act = doc.getElementById("s1-act");  // an action button is a plain button for a local step; only the binding kind is inert
  assert.equal(act.tagName, "BUTTON");
  assert.equal(act.hasAttribute("aria-disabled"), false);
  assert.equal(act.textContent, "Check");
  const before = doc.getElementById("s1-live").textContent;
  act.click();
  assert.equal(doc.getElementById("s1-live").textContent, before);  // it says nothing and starts nothing until a screen script wires it
  const b = doc.getElementById("s1-b");
  assert.equal(b.getAttribute("aria-disabled"), "true");
  assert.ok(b.textContent.includes("(not connected)"));
  b.click();
  assert.equal(doc.getElementById("s1-live").textContent, Core.PREVIEW.inert);
  assert.equal(doc.querySelectorAll('[data-message="SI1-M135"]').length >= 2, true);
  assert.ok(doc.querySelector(".s1-syn"));
  w.close();
});

maybe("DOM: invalid data and missing data write the could-not-start sentence and nothing else (VER17 V17-IMP35-001, V17-IMP35-002)", () => {
  const d = valid(); d.schema = "x";
  const { doc, out } = page(d);
  assert.equal(out.ok, false);
  assert.equal(doc.querySelector("#s1-body").textContent, Core.PREVIEW.start_failed);
  assert.equal(doc.querySelectorAll("h1").length, 0);
  const dom = new JSDOM('<main id="s1-main"><div id="s1-body"></div></main>', { runScripts: "outside-only" });
  dom.window.GenoarchSi1NoBoot = true;
  dom.window.eval(read("web/js/si1_core.js"));
  const r = dom.window.GenoarchSi1Core.boot("gate");
  assert.equal(r.ok, false);
  assert.equal(dom.window.document.getElementById("s1-body").textContent, Core.PREVIEW.start_failed);
});

maybe("DOM: a screen script that throws while wiring leaves the could-not-start sentence and nothing half-built", () => {
  const { doc, out } = page(rich(), { afterRender() { throw new Error("bad data"); } });
  assert.equal(out.ok, false);
  assert.equal(doc.querySelector("#s1-body").textContent, Core.PREVIEW.start_failed);
  assert.equal(doc.querySelectorAll("h1, table, button").length, 0);
  assert.ok(out.errors[0].includes("bad data"));
});

maybe("DOM: markup in a value or a label is shown as text and nothing becomes an element", () => {
  const d = valid();
  d.sections[0].blocks[1].values.stage = "<img src=x onerror=alert(1)>";
  d.sections[0].blocks[0].text = "<b>bold</b> & more";
  const { doc, out } = page(d);
  assert.equal(out.ok, true);
  assert.equal(doc.querySelectorAll("img, b, script").length, 0);
  assert.ok(doc.body.textContent.includes("<img src=x onerror=alert(1)>"));
  assert.ok(doc.body.textContent.includes("<b>bold</b> & more"));
});
